import os
from dotenv import load_dotenv
load_dotenv()
import sys

import uuid
import json
import random
import logging
import asyncio
import aiosqlite
from typing import List, Optional, Tuple, Dict, Any
from fastapi import FastAPI, HTTPException, BackgroundTasks, Header, Query, Depends, UploadFile, File, Form, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel


# Add ROOT_DIR to sys.path so we can import config and services
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from livekit import api
import config
from backend.app.db.database import (
    DB_PATH,
    get_all_calls, 
    create_call, 
    init_db, 
    get_all_agents, 
    get_agent_by_id,
    get_dashboard_summary_data,
    create_agent, 
    update_agent_profile,
    delete_agent_profile,
    duplicate_agent_profile,
    set_agent_status_profile,
    record_audit_event,
    create_knowledge_document_record,
    get_knowledge_documents,
    get_knowledge_document_by_id,
    update_knowledge_document_record,
    delete_knowledge_document_record,
    get_knowledge_health_stats,
    record_search_log,
    get_all_appointments,
    get_all_tenants,
    create_tenant,
    DEFAULT_TENANT_ID,
    create_user,
    get_user_by_email,
    get_user_by_clerk_id,
    sync_clerk_user_in_db,
    update_user_mfa,
    get_workflows,
    get_workflow,
    save_workflow,
    get_phone_numbers,
    rent_phone_number,
    verify_user_organization_membership,
    get_pg_pool,
)
from backend.app.services.knowledge_service import (
    TextFileConnector,
    WebsiteCrawlConnector,
    clean_and_normalize_text,
    chunk_text_semantically,
    vector_store
)
from backend.app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_token,
    decode_clerk_token,
    generate_mfa_secret,
    get_mfa_provisioning_uri,
    verify_mfa_otp
)

app = FastAPI(title="Qeta.in Voice AI Control Plane API", version="2.0.0")

# Enable CORS for Next.js dashboard
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Logger setup
logger = logging.getLogger("api-control-plane")
logging.basicConfig(level=logging.INFO)

def get_user_role(x_user_role: str = Header(default="owner")):
    """Extract role context from request headers."""
    return x_user_role

def require_roles(allowed_roles: List[str]):
    """Verify if the requester possesses permission level."""
    def dependency(role: str = Depends(get_user_role)):
        if role not in allowed_roles:
            raise HTTPException(status_code=403, detail=f"Permission Denied. Required roles: {allowed_roles}")
        return role
    return dependency

# Request validation schemas
class DispatchRequest(BaseModel):
    phoneNumber: str
    prompt: Optional[str] = ""
    modelProvider: Optional[str] = "groq"
    voice: Optional[str] = "aura-asteria-en"
    agentId: Optional[str] = None

class QueueRequest(BaseModel):
    numbers: List[str]
    prompt: Optional[str] = ""
    modelProvider: Optional[str] = "groq"
    voice: Optional[str] = "aura-asteria-en"
    agentId: Optional[str] = None

class AgentModel(BaseModel):
    id: str
    name: str
    systemPrompt: str
    voiceProvider: str = "deepgram"
    voiceUsed: str = "aura-asteria-en"
    modelUsed: str = "groq"
    initialGreeting: Optional[str] = None

# Canonical identity resolution from Clerk JWT
async def get_current_identity(
    request: Request,
    authorization: Optional[str] = Header(None),
    x_tenant_id: Optional[str] = Header(None, alias="X-Tenant-ID"),
    x_clerk_org_id: Optional[str] = Header(None, alias="X-Clerk-Organization-Id"),
    tenant_id: Optional[str] = Query(None, alias="tenantId")
) -> Dict[str, Any]:
    """
    Primary dependency to resolve the authenticated user identity and organization context from Clerk.
    Enforces cryptographic validation and organization membership.
    """
    logger.info(f"[BACKEND DEBUG] ENDPOINT: {request.method} {request.url.path}")
    
    if not authorization or not authorization.startswith("Bearer "):
        logger.warning("[BACKEND DEBUG] Rejecting request: Missing or invalid Authorization Bearer token")
        raise HTTPException(status_code=401, detail="Authentication credentials missing or invalid")
        
    token = authorization.replace("Bearer ", "").strip()
    payload = decode_clerk_token(token)
    if not payload or "sub" not in payload:
        logger.warning("[BACKEND DEBUG] Rejecting request: Cryptographic Clerk JWT token verification failed")
        raise HTTPException(status_code=401, detail="Authentication token invalid or expired")
        
    clerk_user_id = payload["sub"]
    logger.info(f"[BACKEND DEBUG] AUTHENTICATED CLERK USER: {clerk_user_id}")
    
    user = await get_user_by_clerk_id(clerk_user_id)
    if not user:
        logger.warning(f"[BACKEND DEBUG] Rejecting request: Clerk user {clerk_user_id} not found in database")
        raise HTTPException(status_code=401, detail="User identity not synchronized in local database")
        
    # Check if a specific organization context is requested by headers/query
    requested_org = x_clerk_org_id or x_tenant_id or tenant_id
    if requested_org:
        # Check if the user belongs to the requested organization
        has_membership = await verify_user_organization_membership(clerk_user_id, requested_org)
        if not has_membership:
            logger.warning(f"[BACKEND DEBUG] Rejecting request: User {clerk_user_id} does not belong to requested organization {requested_org}")
            raise HTTPException(status_code=403, detail="Access denied to requested organization context")
        organization_id = requested_org
    else:
        organization_id = user.get("tenant_id")
        
    if not organization_id:
        logger.warning(f"[BACKEND DEBUG] Rejecting request: User {clerk_user_id} has no assigned organization context")
        raise HTTPException(status_code=403, detail="User is not assigned to any organization context")
        
    logger.info(f"[BACKEND DEBUG] RESOLVED ORGANIZATION: {organization_id}")
    logger.info(f"[BACKEND DEBUG] DATABASE ORGANIZATION FILTER: organization_id = {organization_id}")
    
    return {
        "clerk_user_id": clerk_user_id,
        "qeta_user_id": clerk_user_id,
        "organization_id": str(organization_id),
        "role": user.get("role", "owner")
    }

async def get_tenant_id(identity: Dict[str, Any] = Depends(get_current_identity)) -> str:
    return identity["organization_id"]

async def get_current_user_and_tenant(identity: Dict[str, Any] = Depends(get_current_identity)) -> Tuple[str, str]:
    return identity["clerk_user_id"], identity["organization_id"]

class TenantCreate(BaseModel):
    name: str

class ClerkSyncRequest(BaseModel):
    clerkUserId: str
    email: str

@app.post("/api/v1/auth/clerk-sync")
async def clerk_auth_sync(req: ClerkSyncRequest, request: Request):
    """
    Clerk Authentication & Automated First-Time Organization Provisioning Endpoint.
    """
    try:
        # Check authorization header
        auth_header = request.headers.get("Authorization")
        clerk_id = req.clerkUserId
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.replace("Bearer ", "").strip()
            payload = decode_clerk_token(token)
            if payload and "sub" in payload:
                clerk_id = payload["sub"]

        # Idempotently sync Clerk user and organization/membership details
        user = await sync_clerk_user_in_db(clerk_id, req.email)
        if not user:
            raise HTTPException(status_code=500, detail="Failed to synchronize user in database.")

        tenant_id = user.get("tenant_id")
        if not tenant_id:
            logger.error(f"User {clerk_id} has no tenant_id after sync_clerk_user_in_db")
            raise HTTPException(status_code=403, detail="Synchronized user is not assigned to any organization")

        return {
            "success": True,
            "isFirstLogin": False,
            "orgId": str(tenant_id),
            "user": {
                "clerkId": str(user["id"]),
                "email": user["email"],
                "role": user.get("role", "owner")
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in clerk_auth_sync: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/v1/auth/me")
@app.get("/api/auth/me")
async def get_current_user_identity(identity: Dict[str, Any] = Depends(get_current_identity)):
    """
    Returns the resolved identity for the currently logged-in Clerk user.
    """
    return {
        "clerk_user_id": identity["clerk_user_id"],
        "qeta_user_id": identity["qeta_user_id"],
        "organization_id": identity["organization_id"],
        "role": identity["role"]
    }

@app.get("/api/v1/auth/tenants")
async def get_tenants():
    try:
        tenants = await get_all_tenants()
        return {"tenants": tenants}
    except Exception as e:
        logger.error(f"Error fetching tenants: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/v1/auth/tenants")
async def add_tenant(req: TenantCreate):
    try:
        tenant = await create_tenant(req.name)
        return {"success": True, "tenant": tenant}
    except Exception as e:
        logger.error(f"Error creating tenant: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.on_event("startup")
async def startup_event():
    await init_db()
    logger.info("Control Plane Database Initialized.")
    from backend.app.services.followup_scheduler import start_scheduler_loop
    asyncio.create_task(start_scheduler_loop())

@app.get("/api/health")
def health_check():
    return {"status": "healthy", "service": "qeta-control-plane"}

@app.get("/api/v1/dashboard/summary")
@app.get("/api/dashboard/summary")
async def get_dashboard_summary(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    try:
        summary = await get_dashboard_summary_data(tenant_id=tenant_id)
        return {"success": True, "tenantId": tenant_id, "summary": summary}
    except Exception as e:
        logger.error(f"Error fetching dashboard summary for tenant {tenant_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/v1/calls")
@app.get("/api/calls")
async def fetch_calls(search: Optional[str] = None, status: Optional[str] = None, tenant_id: str = Depends(get_tenant_id)):
    try:
        calls = await get_all_calls(tenant_id=tenant_id)
        if search:
            search_lower = search.lower()
            calls = [
                c for c in calls 
                if (c.get("phone_number") and search_lower in c["phone_number"].lower()) or 
                   (c.get("room_name") and search_lower in c["room_name"].lower())
            ]
        if status:
            calls = [c for c in calls if c.get("status") == status]
        return {"calls": calls}
    except Exception as e:
        logger.error(f"Error fetching calls: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/calls/{room_name}")
async def fetch_call_detail(room_name: str, tenant_id: str = Depends(get_tenant_id)):
    try:
        calls = await get_all_calls(tenant_id=tenant_id)
        for call in calls:
            if call["room_name"] == room_name:
                return call
        raise HTTPException(status_code=404, detail="Call not found")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching call detail: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/analytics")
async def fetch_analytics(tenant_id: str = Depends(get_tenant_id)):
    try:
        calls = await get_all_calls(tenant_id=tenant_id)
        total_calls = len(calls)
        completed_calls = sum(1 for c in calls if c.get("status") == "completed")
        failed_calls = sum(1 for c in calls if c.get("status") == "failed")
        
        total_duration = sum(float(c.get("duration_seconds") or 0) for c in calls)
        avg_duration = round(total_duration / completed_calls) if completed_calls > 0 else 0
        success_rate = round((completed_calls / total_calls) * 100) if total_calls > 0 else 0
        
        # Simple aggregates by day
        calls_by_day_map = {}
        for c in calls:
            started = c.get("started_at")
            if started:
                date_str = started.split("T")[0]
                calls_by_day_map[date_str] = calls_by_day_map.get(date_str, 0) + 1
        
        calls_by_day = [{"date": k, "count": v} for k, v in sorted(calls_by_day_map.items())]
        
        return {
            "totalCalls": total_calls,
            "completedCalls": completed_calls,
            "failedCalls": failed_calls,
            "avgDuration": avg_duration,
            "successRate": success_rate,
            "callsToday": total_calls, 
            "callsThisWeek": total_calls,
            "callsByDay": calls_by_day
        }
    except Exception as e:
        logger.error(f"Error compiling analytics: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# --- AGENT PROFILE API ENDPOINTS & MULTI-TENANT LIFECYCLE ---

class AgentCreateRequest(BaseModel):
    name: str
    purpose: str = "Receptionist"
    language: str = "en-US"
    voiceProvider: str = "deepgram"
    voiceId: str = "aura-asteria-en"
    greetingMessage: Optional[str] = None
    systemPrompt: Optional[str] = None
    description: Optional[str] = None

class AgentUpdateRequest(BaseModel):
    name: Optional[str] = None
    purpose: Optional[str] = None
    language: Optional[str] = None
    voiceProvider: Optional[str] = None
    voiceId: Optional[str] = None
    greetingMessage: Optional[str] = None
    systemPrompt: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None

PURPOSE_PROMPTS = {
    "Receptionist": {
        "greeting": "Hello! Welcome to our office. How may I direct your call today?",
        "prompt": "You are an articulate, professional AI Receptionist. Answer questions politely, assist callers, and transfer calls appropriately."
    },
    "Sales": {
        "greeting": "Hi there! Thanks for reaching out. I'd love to share how our solutions can help grow your business.",
        "prompt": "You are a high-performing AI Sales Specialist. Engage prospective clients, understand their pain points, and pitch value propositions clearly."
    },
    "Lead Qualification": {
        "greeting": "Hello! I'm calling to verify a few quick details about your recent inquiry.",
        "prompt": "You are a meticulous AI Lead Qualification Agent. Ask qualifying questions to assess budget, authority, need, and timeline (BANT)."
    },
    "Customer Support": {
        "greeting": "Hello! Thank you for contacting customer support. How can I help resolve your issue today?",
        "prompt": "You are a patient and knowledgeable AI Customer Support Representative. Troubleshoot issues calmly and clearly."
    },
    "Appointment Booking": {
        "greeting": "Hi! I can help you schedule an appointment with our team. What date and time works best for you?",
        "prompt": "You are an efficient AI Appointment Booking Assistant. Check availability and collect guest details for scheduled slots."
    },
    "Ecommerce": {
        "greeting": "Hello! Welcome to our online store support. Looking for product info or order status?",
        "prompt": "You are a helpful AI Ecommerce Representative assisting shoppers with product specifications, recommendations, and shipping inquiries."
    },
    "Order Confirmation": {
        "greeting": "Hello! I'm calling to confirm your recent order details and delivery schedule.",
        "prompt": "You are an accurate AI Order Manager verifying order items, delivery addresses, and payment confirmation."
    },
    "Collections": {
        "greeting": "Hello. I am calling regarding your account statement. Do you have a moment to discuss payment options?",
        "prompt": "You are a firm yet professional AI Collections Specialist guiding customers through outstanding balance resolution."
    },
    "Custom": {
        "greeting": "Hello! How can I assist you today?",
        "prompt": "You are a helpful AI voice assistant."
    }
}

@app.get("/api/v1/agents")
@app.get("/api/agents")
async def list_agents(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    try:
        agents = await get_all_agents(tenant_id=tenant_id)
        return {"agents": agents, "tenantId": tenant_id}
    except Exception as e:
        logger.error(f"Error listing agents for tenant {tenant_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/v1/agents")
@app.post("/api/agents")
async def create_new_agent(req: AgentCreateRequest, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    try:
        import uuid as uuid_pkg
        agent_id = f"agent_{uuid_pkg.uuid4().hex[:8]}"
        template = PURPOSE_PROMPTS.get(req.purpose, PURPOSE_PROMPTS["Custom"])
        greeting = req.greetingMessage or template["greeting"]
        prompt = req.systemPrompt or template["prompt"]

        await create_agent(
            agent_id=agent_id,
            name=req.name,
            system_prompt=prompt,
            voice_provider=req.voiceProvider,
            voice_used=req.voiceId,
            initial_greeting=greeting,
            tenant_id=tenant_id,
            description=req.description,
            purpose=req.purpose,
            status="Draft",
            language=req.language,
            user_id=clerk_user_id
        )
        agent = await get_agent_by_id(agent_id, tenant_id=tenant_id)
        return {"success": True, "agent": agent}
    except Exception as e:
        logger.error(f"Error creating agent: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/v1/agents/{agent_id}/readiness")
@app.get("/api/agents/{agent_id}/readiness")
async def get_agent_readiness(agent_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    agent = await get_agent_by_id(agent_id, tenant_id=tenant_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found or access denied.")
        
    agent_ready = True
    voice_ready = True
    phone_ready = True
    knowledge_ready = True
    telephony_ready = True
    test_call_ready = True
    reasons = []

    if not agent.get("name"):
        agent_ready = False
        reasons.append("Agent name is required.")
    if not agent.get("system_prompt"):
        agent_ready = False
        reasons.append("System prompt is required.")

    if not agent.get("voice_id"):
        voice_ready = False
        reasons.append("Agent has no voice configuration selected.")

    try:
        from backend.app.services.telephony_provider import get_telephony_provider
        provider = await get_telephony_provider(str(tenant_id))
    except Exception as e:
        telephony_ready = False
        reasons.append(f"Telephony provider is not connected: {str(e)}")


    import aiosqlite
    from backend.app.db.database import DB_PATH
    has_phone = False
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT id FROM phone_numbers WHERE assigned_agent_id = ? AND organization_id = ? AND status = 'active'",
            (agent_id, str(tenant_id))
        ) as cursor:
            row = await cursor.fetchone()
            if row:
                has_phone = True
    
    if not has_phone:
        phone_ready = False
        reasons.append("No active phone number is currently assigned/bound to this agent.")

    if not (agent_ready and voice_ready and telephony_ready):
        test_call_ready = False

    return {
        "agent_ready": agent_ready,
        "voice_ready": voice_ready,
        "phone_ready": phone_ready,
        "knowledge_ready": knowledge_ready,
        "telephony_ready": telephony_ready,
        "test_call_ready": test_call_ready,
        "reasons": reasons
    }

@app.get("/api/v1/agents/{agent_id}")
@app.get("/api/agents/{agent_id}")
async def get_single_agent(agent_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    agent = await get_agent_by_id(agent_id, tenant_id=tenant_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found or access denied.")
    return {"agent": agent}

@app.patch("/api/v1/agents/{agent_id}")
@app.patch("/api/agents/{agent_id}")
async def patch_agent(agent_id: str, req: AgentUpdateRequest, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    existing = await get_agent_by_id(agent_id, tenant_id=tenant_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Agent not found or access denied.")

    update_dict = {k: v for k, v in req.dict(exclude_unset=True).items() if v is not None}
    if "voiceId" in update_dict:
        update_dict["voice_id"] = update_dict.pop("voiceId")
    if "voiceProvider" in update_dict:
        update_dict["voice_provider"] = update_dict.pop("voiceProvider")
    if "greetingMessage" in update_dict:
        update_dict["greeting_message"] = update_dict.pop("greetingMessage")
    if "systemPrompt" in update_dict:
        update_dict["system_prompt"] = update_dict.pop("systemPrompt")

    updated = await update_agent_profile(agent_id, update_dict, tenant_id=tenant_id, user_id=clerk_user_id)
    return {"success": True, "agent": updated}

@app.delete("/api/v1/agents/{agent_id}")
@app.delete("/api/agents/{agent_id}")
async def delete_agent(agent_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    success = await delete_agent_profile(agent_id, tenant_id=tenant_id, user_id=clerk_user_id)
    if not success:
        raise HTTPException(status_code=404, detail="Agent not found or access denied.")
    return {"success": True, "message": "Agent deleted successfully."}

@app.post("/api/v1/agents/{agent_id}/duplicate")
@app.post("/api/agents/{agent_id}/duplicate")
async def duplicate_agent(agent_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    cloned = await duplicate_agent_profile(agent_id, tenant_id=tenant_id, user_id=clerk_user_id)
    if not cloned:
        raise HTTPException(status_code=404, detail="Agent not found or access denied.")
    return {"success": True, "agent": cloned}

@app.post("/api/v1/agents/{agent_id}/activate")
@app.post("/api/agents/{agent_id}/activate")
async def activate_agent(agent_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    activated = await set_agent_status_profile(agent_id, "Active", tenant_id=tenant_id, user_id=clerk_user_id)
    if not activated:
        raise HTTPException(status_code=404, detail="Agent not found or access denied.")
    return {"success": True, "agent": activated}

@app.post("/api/v1/agents/{agent_id}/pause")
@app.post("/api/agents/{agent_id}/pause")
async def pause_agent(agent_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    paused = await set_agent_status_profile(agent_id, "Paused", tenant_id=tenant_id, user_id=clerk_user_id)
    if not paused:
        raise HTTPException(status_code=404, detail="Agent not found or access denied.")
    return {"success": True, "agent": paused}

@app.post("/api/v1/agents/{agent_id}/test")
@app.post("/api/agents/{agent_id}/test")
async def test_agent(agent_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    agent = await get_agent_by_id(agent_id, tenant_id=tenant_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found or access denied.")

    await record_audit_event(tenant_id, clerk_user_id, agent_id, "agent.tested", {"status": agent.get("status")})

    import uuid as uuid_pkg
    room_name = f"test_room_{uuid_pkg.uuid4().hex[:8]}"
    return {
        "success": True,
        "testSession": {
            "agentId": agent_id,
            "roomName": room_name,
            "agentName": agent.get("name"),
            "greeting": agent.get("greeting_message") or agent.get("initial_greeting"),
            "voice": agent.get("voice_id") or agent.get("voice_used")
        }
    }

# --- ENTERPRISE KNOWLEDGE ENGINE & BACKGROUND WORKERS ---

SUPPORTED_EXTENSIONS = {
    ".pdf": "file_pdf",
    ".docx": "file_docx",
    ".txt": "file_txt",
    ".md": "file_md",
    ".csv": "file_csv"
}

async def process_knowledge_ingestion_background(
    doc_id: str,
    org_id: str,
    agent_id: str,
    source_type: str,
    raw_payload: Any,
    filename: Optional[str] = None
):
    """Background task processing text extraction, cleaning, semantic chunking, and vector indexing."""
    try:
        await update_knowledge_document_record(doc_id, org_id, agent_id, {"status": "processing"})

        extracted_text = ""
        page_count = 1

        if source_type in ("file_pdf", "file_docx", "file_txt", "file_md", "file_csv"):
            connector = TextFileConnector()
            res = await connector.extract_text(raw_payload, filename or "file.txt")
            extracted_text = res["text"]
            page_count = res.get("pages", 1)
        elif source_type == "website":
            connector = WebsiteCrawlConnector()
            res = await connector.extract_text(raw_payload)
            extracted_text = res["text"]
            page_count = 1
        elif source_type in ("manual_note", "faq"):
            extracted_text = str(raw_payload)
            page_count = 1

        if not extracted_text.strip():
            raise ValueError("No extractable text content found.")

        # Clean & Normalize
        cleaned_text = clean_and_normalize_text(extracted_text)

        # Semantic Chunking & Structural FAQ Detection
        chunks = chunk_text_semantically(cleaned_text)

        # Index Chunks into Vector Store Abstraction
        await vector_store.upsert_chunks(org_id, agent_id, doc_id, chunks)

        # Update Document Record State
        await update_knowledge_document_record(doc_id, org_id, agent_id, {
            "status": "completed",
            "page_count": page_count,
            "chunk_count": len(chunks),
            "last_indexed_at": datetime.utcnow().isoformat()
        })
        logger.info(f"Knowledge document {doc_id} successfully indexed ({len(chunks)} chunks, {page_count} pages).")
    except Exception as e:
        logger.error(f"Knowledge ingestion error for doc {doc_id}: {e}")
        await update_knowledge_document_record(doc_id, org_id, agent_id, {
            "status": "failed",
            "error_message": str(e)
        })

async def resolve_target_agent(agent_id: str, tenant_id: str, clerk_user_id: str = None):
    """Retrieve target agent or auto-provision default_agent for organization if default_agent requested."""
    agent = await get_agent_by_id(agent_id, tenant_id=tenant_id)
    if agent:
        return agent
    
    if agent_id == "default_agent":
        existing_agents = await get_all_agents(tenant_id=tenant_id)
        if existing_agents:
            return existing_agents[0]
        
        await create_agent(
            agent_id="default_agent",
            name="Global Workspace Agent",
            system_prompt="You are a helpful AI employee.",
            voice_provider="deepgram",
            voice_used="aura-asteria-en",
            initial_greeting="Hello! How can I assist your business today?",
            purpose="General Knowledge",
            tenant_id=tenant_id,
            status="Active",
            language="en-US",
            user_id=clerk_user_id
        )
        return await get_agent_by_id("default_agent", tenant_id=tenant_id)
    
    return None

class WebsiteImportRequest(BaseModel):
    url: str

class ManualNoteRequest(BaseModel):
    title: str
    content: str

class KnowledgePatchRequest(BaseModel):
    name: Optional[str] = None
    isActive: Optional[bool] = None

@app.get("/api/v1/agents/{agent_id}/knowledge/documents")
@app.get("/api/agents/{agent_id}/knowledge/documents")
async def list_agent_documents(agent_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    agent = await resolve_target_agent(agent_id, tenant_id, clerk_user_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found or access denied.")
    target_agent_id = agent["id"]
    docs = await get_knowledge_documents(tenant_id, target_agent_id)
    return {"documents": docs}

@app.post("/api/v1/agents/{agent_id}/knowledge/upload")
@app.post("/api/agents/{agent_id}/knowledge/upload")
async def upload_agent_knowledge_file(
    agent_id: str,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    clerk_user_id, tenant_id = context
    agent = await resolve_target_agent(agent_id, tenant_id, clerk_user_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found or access denied.")
    target_agent_id = agent["id"]

    ext = os.path.splitext(file.filename.lower())[1]
    source_type = SUPPORTED_EXTENSIONS.get(ext, "file_txt")

    content_bytes = await file.read()
    import uuid as uuid_pkg
    doc_id = f"doc_{uuid_pkg.uuid4().hex[:8]}"

    doc = await create_knowledge_document_record(
        doc_id=doc_id,
        org_id=tenant_id,
        agent_id=target_agent_id,
        name=file.filename,
        source_type=source_type,
        file_size=len(content_bytes),
        uploaded_by=clerk_user_id
    )

    background_tasks.add_task(
        process_knowledge_ingestion_background,
        doc_id, tenant_id, target_agent_id, source_type, content_bytes, file.filename
    )

    return {"success": True, "document": doc, "message": "Document upload queued for processing."}

@app.post("/api/v1/agents/{agent_id}/knowledge/website")
@app.post("/api/agents/{agent_id}/knowledge/website")
async def import_agent_website(
    agent_id: str,
    req: WebsiteImportRequest,
    background_tasks: BackgroundTasks,
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    clerk_user_id, tenant_id = context
    agent = await resolve_target_agent(agent_id, tenant_id, clerk_user_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found or access denied.")
    target_agent_id = agent["id"]

    import uuid as uuid_pkg
    doc_id = f"doc_{uuid_pkg.uuid4().hex[:8]}"
    domain_name = req.url.replace("https://", "").replace("http://", "").split("/")[0]

    doc = await create_knowledge_document_record(
        doc_id=doc_id,
        org_id=tenant_id,
        agent_id=target_agent_id,
        name=f"Website: {domain_name}",
        source_type="website",
        source_url_or_path=req.url,
        uploaded_by=clerk_user_id
    )

    background_tasks.add_task(
        process_knowledge_ingestion_background,
        doc_id, tenant_id, target_agent_id, "website", req.url
    )

    return {"success": True, "document": doc, "message": "Website crawling queued for background indexing."}

@app.post("/api/v1/agents/{agent_id}/knowledge/notes")
@app.post("/api/agents/{agent_id}/knowledge/notes")
async def add_agent_manual_note(
    agent_id: str,
    req: ManualNoteRequest,
    background_tasks: BackgroundTasks,
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    clerk_user_id, tenant_id = context
    agent = await resolve_target_agent(agent_id, tenant_id, clerk_user_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found or access denied.")
    target_agent_id = agent["id"]

    import uuid as uuid_pkg
    doc_id = f"doc_{uuid_pkg.uuid4().hex[:8]}"

    doc = await create_knowledge_document_record(
        doc_id=doc_id,
        org_id=tenant_id,
        agent_id=target_agent_id,
        name=f"Note: {req.title}",
        source_type="manual_note",
        file_size=len(req.content.encode("utf-8")),
        uploaded_by=clerk_user_id
    )

    note_text = f"Business Note Title: {req.title}\n{req.content}"
    background_tasks.add_task(
        process_knowledge_ingestion_background,
        doc_id, tenant_id, target_agent_id, "manual_note", note_text
    )

    return {"success": True, "document": doc, "message": "Manual note saved and queued for indexing."}

@app.get("/api/v1/agents/{agent_id}/knowledge/search")
@app.get("/api/agents/{agent_id}/knowledge/search")
async def search_agent_knowledge(
    agent_id: str,
    q: str = Query(..., alias="q"),
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    clerk_user_id, tenant_id = context
    agent = await resolve_target_agent(agent_id, tenant_id, clerk_user_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found or access denied.")
    target_agent_id = agent["id"]

    results = await vector_store.search(tenant_id, target_agent_id, q, top_k=3)
    top_score = results[0]["score"] if results else 0.0
    await record_search_log(tenant_id, target_agent_id, clerk_user_id, q, len(results), top_score)

    enriched_results = []
    for r in results:
        doc = await get_knowledge_document_by_id(r["document_id"], tenant_id, target_agent_id)
        doc_name = doc["name"] if doc else "Unknown Source"
        enriched_results.append({
            "answer": r["content"],
            "confidence": f"{int(min(100, r['score'] * 100))}%",
            "sourceDocument": doc_name,
            "pageNumber": r.get("page_number", 1),
            "type": r.get("type", "paragraph"),
            "timestamp": datetime.utcnow().isoformat()
        })

    return {"query": q, "results": enriched_results}

@app.get("/api/v1/agents/{agent_id}/knowledge/health")
@app.get("/api/agents/{agent_id}/knowledge/health")
async def get_agent_knowledge_health(agent_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    agent = await resolve_target_agent(agent_id, tenant_id, clerk_user_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found or access denied.")
    target_agent_id = agent["id"]

    stats = await get_knowledge_health_stats(tenant_id, target_agent_id)
    return {"health": stats}

@app.patch("/api/v1/agents/{agent_id}/knowledge/documents/{doc_id}")
@app.patch("/api/agents/{agent_id}/knowledge/documents/{doc_id}")
async def patch_agent_knowledge_document(
    agent_id: str,
    doc_id: str,
    req: KnowledgePatchRequest,
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    clerk_user_id, tenant_id = context
    agent = await resolve_target_agent(agent_id, tenant_id, clerk_user_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found or access denied.")
    target_agent_id = agent["id"]

    doc = await get_knowledge_document_by_id(doc_id, tenant_id, target_agent_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found or access denied.")

    update_payload = {}
    if req.name: update_payload["name"] = req.name
    if req.isActive is not None: update_payload["is_active"] = 1 if req.isActive else 0

    await update_knowledge_document_record(doc_id, tenant_id, target_agent_id, update_payload)
    updated_doc = await get_knowledge_document_by_id(doc_id, tenant_id, target_agent_id)
    return {"success": True, "document": updated_doc}

@app.delete("/api/v1/agents/{agent_id}/knowledge/documents/{doc_id}")
@app.delete("/api/agents/{agent_id}/knowledge/documents/{doc_id}")
async def delete_agent_knowledge_document(
    agent_id: str,
    doc_id: str,
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    clerk_user_id, tenant_id = context
    agent = await resolve_target_agent(agent_id, tenant_id, clerk_user_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found or access denied.")
    target_agent_id = agent["id"]

    success = await delete_knowledge_document_record(doc_id, tenant_id, target_agent_id, user_id=clerk_user_id)
    if not success:
        raise HTTPException(status_code=404, detail="Document not found or access denied.")
    return {"success": True, "message": "Document and embeddings deleted successfully."}

@app.post("/api/v1/agents/{agent_id}/knowledge/documents/{doc_id}/reindex")
@app.post("/api/agents/{agent_id}/knowledge/documents/{doc_id}/reindex")
async def reindex_agent_knowledge_document(
    agent_id: str,
    doc_id: str,
    background_tasks: BackgroundTasks,
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    clerk_user_id, tenant_id = context
    agent = await resolve_target_agent(agent_id, tenant_id, clerk_user_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found or access denied.")
    target_agent_id = agent["id"]

    doc = await get_knowledge_document_by_id(doc_id, tenant_id, target_agent_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found or access denied.")

    await update_knowledge_document_record(doc_id, tenant_id, target_agent_id, {
        "status": "queued",
        "version": doc.get("version", 1) + 1
    })

    background_tasks.add_task(
        process_knowledge_ingestion_background,
        doc_id, tenant_id, target_agent_id, doc["source_type"], doc.get("source_url_or_path") or doc["name"], doc["name"]
    )

    return {"success": True, "message": "Re-indexing job queued."}


# --- APPOINTMENTS BOOKED VIEW ---
@app.get("/api/v1/appointments")
@app.get("/api/appointments")
async def fetch_appointments(tenant_id: str = Depends(get_tenant_id)):
    try:
        slots = await get_all_appointments(tenant_id=tenant_id)
        return {"appointments": slots}
    except Exception as e:
        logger.error(f"Error fetching appointments: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/dispatch")
async def dispatch_single_call(
    req: DispatchRequest, 
    tenant_id: str = Depends(get_tenant_id),
    _role: str = Depends(require_roles(["owner", "admin", "manager"]))
):
    try:
        url = os.getenv("LIVEKIT_URL")
        api_key = os.getenv("LIVEKIT_API_KEY")
        api_secret = os.getenv("LIVEKIT_API_SECRET")
        
        if not (url and api_key and api_secret):
            raise HTTPException(status_code=500, detail="Missing LiveKit API Credentials.")

        room_name = f"call-{req.phoneNumber.replace('+', '')}-{random.randint(1000, 9999)}"
        
        metadata = json.dumps({
            "phone_number": req.phoneNumber,
            "user_prompt": req.prompt or "",
            "model_provider": req.modelProvider or "groq",
            "voice_id": req.voice or "aura-asteria-en",
            "agent_id": req.agentId,
            "tenant_id": tenant_id
        })

        # Initialize LiveKit client
        lk_api = api.LiveKitAPI(url=url, api_key=api_key, api_secret=api_secret)
        
        # Create explicit agent dispatch
        dispatch_req = api.CreateAgentDispatchRequest(
            agent_name="outbound-caller",
            room=room_name,
            metadata=metadata
        )
        dispatch = await lk_api.agent_dispatch.create_dispatch(dispatch_req)
        await lk_api.aclose()

        return {
            "success": True,
            "roomName": room_name,
            "dispatchId": dispatch.id
        }
    except Exception as e:
        logger.error(f"Error dispatching outbound call: {e}")
        raise HTTPException(status_code=500, detail=str(e))

async def process_bulk_queue(numbers: List[str], prompt: str, model: str, voice: str, agent_id: Optional[str] = None):
    url = os.getenv("LIVEKIT_URL")
    api_key = os.getenv("LIVEKIT_API_KEY")
    api_secret = os.getenv("LIVEKIT_API_SECRET")
    
    if not (url and api_key and api_secret):
        logger.error("Missing LiveKit API Credentials.")
        return
        
    lk_api = api.LiveKitAPI(url=url, api_key=api_key, api_secret=api_secret)
    for phoneNumber in numbers:
        try:
            room_name = f"call-{phoneNumber.replace('+', '')}-{random.randint(1000, 9999)}"
            metadata = json.dumps({
                "phone_number": phoneNumber,
                "user_prompt": prompt or "",
                "model_provider": model or "groq",
                "voice_id": voice or "aura-asteria-en",
                "agent_id": agent_id
            })
            
            # Create agent dispatch for explicit assignment
            dispatch_req = api.CreateAgentDispatchRequest(
                agent_name="outbound-caller",
                room=room_name,
                metadata=metadata
            )
            await lk_api.agent_dispatch.create_dispatch(dispatch_req)
            logger.info(f"Dispatched agent for bulk call {phoneNumber} in room {room_name}")
            
            await asyncio.sleep(0.2)
        except Exception as e:
            logger.error(f"Failed bulk dispatch for {phoneNumber}: {e}")
            
    await lk_api.aclose()

from backend.app.db.database import add_campaign_lead

@app.post("/api/queue")
async def dispatch_bulk_queue(
    req: QueueRequest, 
    tenant_id: str = Depends(get_tenant_id),
    _role: str = Depends(require_roles(["owner", "admin", "manager"]))
):
    if not req.numbers:
        raise HTTPException(status_code=400, detail="Empty phone numbers list.")
        
    for num in req.numbers:
        await add_campaign_lead(
            phone_number=num,
            prompt=req.prompt,
            model=req.modelProvider or "groq",
            voice=req.voice or "aura-asteria-en",
            agent_id=req.agentId,
            tenant_id=tenant_id
        )
    return {
        "success": True,
        "message": f"Successfully queued {len(req.numbers)} outbound calls in database campaign queue."
    }

@app.get("/api/v1/voices")
@app.get("/api/voices")
def get_voices():
    return {
        "voices": [
            # Deepgram Nova-2 Voices
            {"id": "aura-asteria-en", "name": "Asteria (English - Warm Female)", "provider": "deepgram", "language": "en-US", "gender": "female"},
            {"id": "aura-orion-en", "name": "Orion (English - Executive Male)", "provider": "deepgram", "language": "en-US", "gender": "male"},
            {"id": "aura-luna-en", "name": "Luna (English - Friendly Female)", "provider": "deepgram", "language": "en-US", "gender": "female"},
            {"id": "aura-arcas-en", "name": "Arcas (English - Deep Male)", "provider": "deepgram", "language": "en-US", "gender": "male"},
            
            # ElevenLabs Multilingual v2 Voices
            {"id": "21m00Tcm4TlvDq8ikWAM", "name": "Rachel (Calm & Professional)", "provider": "elevenlabs", "language": "en-US", "gender": "female"},
            {"id": "AZnzlk1XvdvUeBnXmlld", "name": "Domi (Energetic Sales)", "provider": "elevenlabs", "language": "en-US", "gender": "female"},
            {"id": "EXAVITQu4vr4xnSDxMaL", "name": "Bella (Conversational)", "provider": "elevenlabs", "language": "en-US", "gender": "female"},
            {"id": "ErXwobaYiN019PkySvjV", "name": "Antoni (Authoritative Male)", "provider": "elevenlabs", "language": "en-US", "gender": "male"},
            {"id": "TxGEqnHWrfWFTfGW9XjX", "name": "Josh (Young Professional Male)", "provider": "elevenlabs", "language": "en-US", "gender": "male"},

            # Cartesia Sonic Ultra-Low Latency Voices
            {"id": "f786b574-daa5-4673-aa0c-cbe3e8534c02", "name": "Sonic Female (Ultra-Fast)", "provider": "cartesia", "language": "en-US", "gender": "female"},
            {"id": "a0e99841-438c-4a64-b679-ae501e7d6091", "name": "Sonic Male (Ultra-Fast)", "provider": "cartesia", "language": "en-US", "gender": "male"},

            # OpenAI TTS Voices
            {"id": "alloy", "name": "Alloy (Balanced Neutral)", "provider": "openai", "language": "en-US", "gender": "neutral"},
            {"id": "nova", "name": "Nova (Bright Female)", "provider": "openai", "language": "en-US", "gender": "female"},
            {"id": "onyx", "name": "Onyx (Deep Male)", "provider": "openai", "language": "en-US", "gender": "male"},

            # Sarvam AI Indic Voices
            {"id": "anushka", "name": "Anushka (Hindi & South Asian)", "provider": "sarvam", "language": "hi-IN", "gender": "female"},
            {"id": "aravind", "name": "Aravind (Hindi & South Asian)", "provider": "sarvam", "language": "hi-IN", "gender": "male"}
        ]
    }

class WizardCompileRequest(BaseModel):
    id: str
    companyName: str
    industry: str
    website: Optional[str] = ""
    description: str
    services: Optional[str] = ""
    voice: Optional[str] = "aura-asteria-en"
    style: Optional[str] = "Professional"
    greetingStyle: Optional[str] = "Formal"
    objectives: Optional[str] = "Appointment Booking"

@app.post("/api/v1/wizard/compile")
async def compile_wizard_prompt(
    req: WizardCompileRequest, 
    tenant_id: str = Depends(get_tenant_id), 
    _role: str = Depends(require_roles(["owner", "admin", "manager"]))
):
    try:
        # Formulate initial greeting based on style
        if req.greetingStyle.lower() == "friendly":
            initial_greeting = f"Hey there! This is Ria from {req.companyName}. Hope you're doing great. Got a quick minute to chat?"
        else:
            initial_greeting = f"Hello. This is Ria calling from {req.companyName}. I hope you are well. Do you have a moment to speak?"
            
        system_prompt = f"""You are Ria, a highly skilled AI employee at {req.companyName} operating in the {req.industry} industry.
Your official website is {req.website}.
Business Description: {req.description}
Key Offerings & Services: {req.services}

Your Primary Objective: {req.objectives}
Communication Style & Personality: {req.style} and helpful. Avoid robotic speech and narrations.

Conversational Voice Guidelines (CRITICAL):
1. **Natural Sentence Flow**: Speak in natural, complete sentences containing twelve to twenty words. Avoid cutting phrases mid-thought. Use standard grammatical punctuation naturally.
2. **Interactive Pace**: Keep responses conversational. Ask clarifying questions instead of giving long paragraphs.
3. **Voice-Friendly Formatting**: Never output markdown lists, bullet points, asterisks, or raw symbols. Always spell out digits, currency, and dates completely (e.g. "seven" instead of "7", "one hundred" instead of "100").
4. **Bilingual Rules**: Always respond in the EXACT language the customer uses. Never mix languages within a single response.
5. **Active Session**: You are already in the call. You have already greeted the customer with: '{initial_greeting}' Do not repeat this greeting. Acknowledge their response directly.
"""
        # Save compiled agent profile
        await create_agent(
            agent_id=req.id,
            name=f"{req.companyName} AI Employee",
            system_prompt=system_prompt,
            voice_provider="deepgram" if "aura" in req.voice else ("cartesia" if len(req.voice) > 20 else "sarvam"),
            voice_used=req.voice,
            model_used="groq",
            initial_greeting=initial_greeting,
            tenant_id=tenant_id,
            brand_tone=req.style,
            greeting_style=req.greetingStyle,
            description=req.description
        )
        return {
            "success": True, 
            "message": "AI Employee compiled and configured successfully.",
            "agent": {
                "id": req.id,
                "name": f"{req.companyName} AI Employee",
                "systemPrompt": system_prompt,
                "initialGreeting": initial_greeting,
                "voice": req.voice
            }
        }
    except Exception as e:
        logger.error(f"Error compiling wizard agent: {e}")
        raise HTTPException(status_code=500, detail=str(e))




# Onboarding logic removed. User proceeds directly to dashboard.

import re
from backend.app.services.rag_service import add_document

def chunk_text(text: str, size: int = 500) -> List[str]:
    return [text[i:i+size] for i in range(0, len(text), size)]

@app.post("/api/v1/knowledge/upload")
async def upload_knowledge_file(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    tenant_id: str = Depends(get_tenant_id),
    _role: str = Depends(require_roles(["owner", "admin", "manager"]))
):
    try:
        content = await file.read()
        file_name = file.filename or "unknown.txt"
        
        # Resilient text extraction
        if file_name.endswith(".txt") or file_name.endswith(".csv") or file_name.endswith(".json"):
            try:
                text = content.decode("utf-8")
            except Exception:
                text = content.decode("latin-1")
        else:
            words = re.findall(rb'[a-zA-Z0-9\s\.,!\?@#\$%\^&\*\(\)\-_=\+\[\]\{\}\\\|;:\'\",<>\/\?]{4,}', content)
            text = " ".join([w.decode('ascii', errors='ignore') for w in words])
            
        if not text.strip():
            raise HTTPException(status_code=400, detail="Could not extract readable text from file.")
            
        chunks = chunk_text(text)
        logger.info(f"Ingesting file {file_name} for tenant {tenant_id} divided into {len(chunks)} chunks.")
        
        for idx, chunk in enumerate(chunks):
            doc_id = f"doc-{file_name.lower().replace('.', '-')}-{idx}"
            background_tasks.add_task(
                add_document,
                tenant_id=tenant_id,
                doc_id=doc_id,
                text=chunk,
                metadata={"file_name": file_name, "chunk_index": idx}
            )
            
        return {
            "success": True,
            "message": f"Successfully parsed {file_name}. Queued {len(chunks)} text chunks for background vector indexing."
        }
    except Exception as e:
        logger.error(f"Error uploading knowledge: {e}")
        raise HTTPException(status_code=500, detail=str(e))

from datetime import datetime, timedelta
from backend.app.db.database import get_pending_campaign_leads, update_campaign_lead_status

async def campaign_scheduler_loop():
    """Asynchronous background scheduler that executes outbound dialing jobs."""
    logger.info("Starting background Campaign Scheduler Loop...")
    url = os.getenv("LIVEKIT_URL")
    api_key = os.getenv("LIVEKIT_API_KEY")
    api_secret = os.getenv("LIVEKIT_API_SECRET")
    
    while True:
        try:
            # Query pending campaign tasks across all tenants
            leads = await get_pending_campaign_leads(limit=3)
            for lead in leads:
                lead_id = lead["id"]
                phone_number = lead["phone_number"]
                tenant_id = lead.get("tenant_id") or "default"
                attempts = lead.get("attempts", 0) + 1
                
                logger.info(f"[DIALER] Processing campaign call to {phone_number} (Attempt {attempts})...")
                
                try:
                    if not (url and api_key and api_secret):
                        raise Exception("Missing LiveKit API Credentials.")
                        
                    # Lookup the caller ID (assigned phone number for this agent in this organization)
                    caller_id = None
                    agent_id = lead.get("agent_id")
                    if agent_id:
                        async with aiosqlite.connect(DB_PATH) as db:
                            db.row_factory = aiosqlite.Row
                            async with db.execute(
                                """SELECT phone_number FROM phone_numbers 
                                   WHERE assigned_agent_id = ? AND organization_id = ? AND status = 'active'""",
                                (str(agent_id), str(tenant_id))
                            ) as cursor:
                                pn_row = await cursor.fetchone()
                                if pn_row:
                                    caller_id = pn_row["phone_number"]

                    room_name = f"call-{phone_number.replace('+', '')}-{random.randint(1000, 9999)}"
                    metadata = json.dumps({
                        "phone_number": phone_number,
                        "user_prompt": lead.get("prompt") or "",
                        "model_provider": lead.get("model") or "groq",
                        "voice_id": lead.get("voice") or "aura-asteria-en",
                        "agent_id": agent_id,
                        "tenant_id": tenant_id,
                        "caller_id": caller_id
                    })
                    
                    # Register LiveKit Dispatch
                    lk_api = api.LiveKitAPI(url=url, api_key=api_key, api_secret=api_secret)
                    dispatch_req = api.CreateAgentDispatchRequest(
                        agent_name="outbound-caller",
                        room=room_name,
                        metadata=metadata
                    )
                    await lk_api.agent_dispatch.create_dispatch(dispatch_req)
                    await lk_api.aclose()
                    
                    # Initiate outbound call via provider if caller_id is mapped
                    if caller_id:
                        try:
                            provider_inst = await get_telephony_provider(str(tenant_id))
                            sip_domain = os.getenv("VOBIZ_SIP_DOMAIN") or "sip.livekit.cloud"

                            await provider_inst.make_call(
                                from_number=caller_id,
                                to_number=phone_number,
                                sip_uri=f"sip:{room_name}@{sip_domain}"
                            )
                            logger.info(f"[DIALER] Placed outbound carrier call from {caller_id} to {phone_number}")
                        except Exception as e:
                            logger.error(f"[DIALER] Telephony provider make_call failed: {e}")
                    
                    # Update status to completed/calling
                    await update_campaign_lead_status(lead_id, "calling", attempts, tenant_id=tenant_id)
                    logger.info(f"[DIALER] Dispatched call to {phone_number} successfully.")
                    
                except Exception as ex:
                    logger.error(f"[DIALER] Failed dispatch for {phone_number}: {ex}")
                    # Schedule next retry in 2 minutes
                    retry_time = (datetime.now() + timedelta(minutes=2)).isoformat()
                    new_status = "failed" if attempts >= 3 else "pending"
                    await update_campaign_lead_status(lead_id, new_status, attempts, next_retry=retry_time, tenant_id=tenant_id)
                    
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.error(f"[DIALER] Error in campaign loop: {e}")
            await asyncio.sleep(15)

class WorkflowSaveRequest(BaseModel):
    id: Optional[str] = None
    name: str
    flow_json: dict

@app.get("/api/v1/workflows")
async def fetch_workflows(tenant_id: str = Depends(get_tenant_id)):
    data = await get_workflows(tenant_id)
    return {"success": True, "workflows": data}

@app.get("/api/v1/workflows/{workflow_id}")
async def fetch_workflow_by_id(workflow_id: str, tenant_id: str = Depends(get_tenant_id)):
    data = await get_workflow(workflow_id, tenant_id)
    if not data:
        raise HTTPException(status_code=404, detail="Workflow not found.")
    return {"success": True, "workflow": data}

@app.post("/api/v1/workflows")
async def save_new_workflow(req: WorkflowSaveRequest, tenant_id: str = Depends(get_tenant_id)):
    data = await save_workflow(req.id, req.name, req.flow_json, tenant_id)
    if not data:
         raise HTTPException(status_code=500, detail="Failed to save workflow.")
    return {"success": True, "workflow": data}

class NumberRentRequest(BaseModel):
    phoneNumber: str

class NumberAssignRequest(BaseModel):
    phoneNumber: str
    agentId: Optional[str] = None

@app.get("/api/v1/numbers")
async def fetch_tenant_numbers(tenant_id: str = Depends(get_tenant_id)):
    data = await get_phone_numbers(tenant_id)
    return {"success": True, "numbers": data}

@app.post("/api/v1/numbers/rent")
async def rent_new_tenant_number(req: NumberRentRequest, tenant_id: str = Depends(get_tenant_id)):
    data = await rent_phone_number(req.phoneNumber, tenant_id)
    if not data:
         raise HTTPException(status_code=500, detail="Failed to allocate number.")
    return {"success": True, "number": data}

@app.post("/api/v1/numbers/assign")
async def assign_tenant_number(req: NumberAssignRequest, tenant_id: str = Depends(get_tenant_id)):
    data = await assign_phone_number(req.phoneNumber, req.agentId, tenant_id)
    if not data:
         raise HTTPException(status_code=500, detail="Assignment failed.")
    return {"success": True, "number": data}

from backend.app.services.campaign_dispatcher import campaign_dispatcher
from backend.app.db.database import (
    create_campaign_record,
    get_campaigns_for_tenant,
    get_campaign_by_id,
    update_campaign_status,
    delete_campaign_record,
    bulk_insert_campaign_leads,
    get_campaign_leads
)

class CampaignCreateRequest(BaseModel):
    name: str
    agentId: Optional[str] = None
    agent_id: Optional[str] = None
    callerPhoneNumber: Optional[str] = None
    concurrencyLimit: Optional[int] = 5
    maxRetries: Optional[int] = 2

    def get_agent_id(self) -> str:
        return self.agentId or self.agent_id or ""

class LeadItem(BaseModel):
    name: Optional[str] = "Contact"
    phoneNumber: str
    customVariables: Optional[Dict[str, Any]] = {}

class BulkLeadUploadRequest(BaseModel):
    leads: List[LeadItem]

@app.get("/api/v1/campaigns")
@app.get("/api/campaigns")
async def list_tenant_campaigns(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    campaigns = await get_campaigns_for_tenant(tenant_id)
    return {"success": True, "campaigns": campaigns}

@app.post("/api/v1/campaigns")
@app.post("/api/campaigns")
async def create_tenant_campaign(req: CampaignCreateRequest, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    target_agent_id = req.get_agent_id()
    if not target_agent_id:
        raise HTTPException(status_code=422, detail="agent_id or agentId is required to create a campaign.")
    campaign = await create_campaign_record(
        tenant_id=tenant_id,
        name=req.name,
        agent_id=target_agent_id,
        caller_phone_number=req.callerPhoneNumber,
        concurrency_limit=req.concurrencyLimit or 5,
        max_retries=req.maxRetries or 2,
        user_id=clerk_user_id
    )
    return {"success": True, "campaign": campaign}

@app.get("/api/v1/campaigns/{campaign_id}")
@app.get("/api/campaigns/{campaign_id}")
async def get_tenant_campaign(campaign_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    campaign = await get_campaign_by_id(campaign_id, tenant_id)
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found.")
    leads = await get_campaign_leads(campaign_id, tenant_id, limit=50)
    return {"success": True, "campaign": campaign, "leads": leads}

@app.post("/api/v1/campaigns/{campaign_id}/leads/upload")
@app.post("/api/campaigns/{campaign_id}/leads/upload")
async def upload_campaign_leads(
    campaign_id: str,
    req: BulkLeadUploadRequest,
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    clerk_user_id, tenant_id = context
    campaign = await get_campaign_by_id(campaign_id, tenant_id)
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found.")

    formatted_leads = [
        {"name": l.name, "phone_number": l.phoneNumber, "custom_variables": l.customVariables}
        for l in req.leads
    ]
    inserted_count = await bulk_insert_campaign_leads(campaign_id, tenant_id, formatted_leads)
    return {"success": True, "insertedCount": inserted_count, "message": f"Uploaded {inserted_count} leads to campaign."}

@app.post("/api/v1/campaigns/{campaign_id}/start")
@app.post("/api/campaigns/{campaign_id}/start")
async def start_tenant_campaign(campaign_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    campaign = await get_campaign_by_id(campaign_id, tenant_id)
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found.")

    await campaign_dispatcher.start_campaign_dispatch(campaign_id, tenant_id)
    return {"success": True, "message": "Campaign dispatcher started."}

@app.post("/api/v1/campaigns/{campaign_id}/pause")
@app.post("/api/campaigns/{campaign_id}/pause")
async def pause_tenant_campaign(campaign_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    campaign = await get_campaign_by_id(campaign_id, tenant_id)
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found.")

    await campaign_dispatcher.pause_campaign_dispatch(campaign_id, tenant_id)
    return {"success": True, "message": "Campaign dispatcher paused."}

@app.delete("/api/v1/campaigns/{campaign_id}")
@app.delete("/api/campaigns/{campaign_id}")
async def delete_tenant_campaign(campaign_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    await campaign_dispatcher.pause_campaign_dispatch(campaign_id, tenant_id)
    success = await delete_campaign_record(campaign_id, tenant_id, user_id=clerk_user_id)
    if not success:
        raise HTTPException(status_code=404, detail="Campaign not found.")
    return {"success": True, "message": "Campaign deleted successfully."}

from backend.app.services.crm_service import crm_service
from backend.app.db.database import (
    create_or_update_crm_profile,
    get_crm_profiles_for_tenant,
    get_crm_profile_by_id,
    update_crm_profile_stage,
    add_crm_activity_record,
    get_crm_profile_activities,
    delete_crm_profile_record
)

class CRMProfileCreateRequest(BaseModel):
    phoneNumber: str
    fullName: Optional[str] = "Unknown Lead"
    email: Optional[str] = None
    companyName: Optional[str] = None
    stage: Optional[str] = "lead"
    leadScore: Optional[int] = 0
    memorySummary: Optional[str] = None
    customFields: Optional[Dict[str, Any]] = {}

class CRMStageUpdateRequest(BaseModel):
    stage: str

class CRMNoteAddRequest(BaseModel):
    note: str

@app.get("/api/v1/crm/profiles")
@app.get("/api/crm/profiles")
async def list_tenant_crm_profiles(
    stage: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    clerk_user_id, tenant_id = context
    profiles = await get_crm_profiles_for_tenant(tenant_id, stage=stage, search=search)
    return {"success": True, "profiles": profiles}

@app.post("/api/v1/crm/profiles")
@app.post("/api/crm/profiles")
async def create_or_update_tenant_crm_profile(
    req: CRMProfileCreateRequest,
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    clerk_user_id, tenant_id = context
    profile = await create_or_update_crm_profile(
        tenant_id=tenant_id,
        phone_number=req.phoneNumber,
        full_name=req.fullName,
        email=req.email,
        company_name=req.companyName,
        stage=req.stage or "lead",
        lead_score=req.leadScore or 0,
        memory_summary=req.memorySummary,
        custom_fields=req.customFields,
        user_id=clerk_user_id
    )
    return {"success": True, "profile": profile}

@app.get("/api/v1/crm/profiles/{profile_id}")
@app.get("/api/crm/profiles/{profile_id}")
async def get_tenant_crm_profile(profile_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    profile = await get_crm_profile_by_id(profile_id, tenant_id)
    if not profile:
        raise HTTPException(status_code=404, detail="CRM profile not found.")
    activities = await get_crm_profile_activities(profile_id, tenant_id)
    return {"success": True, "profile": profile, "activities": activities}

@app.patch("/api/v1/crm/profiles/{profile_id}/stage")
@app.patch("/api/crm/profiles/{profile_id}/stage")
async def update_tenant_crm_stage(
    profile_id: str,
    req: CRMStageUpdateRequest,
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    clerk_user_id, tenant_id = context
    profile = await get_crm_profile_by_id(profile_id, tenant_id)
    if not profile:
        raise HTTPException(status_code=404, detail="CRM profile not found.")

    await update_crm_profile_stage(profile_id, tenant_id, req.stage)
    updated_profile = await get_crm_profile_by_id(profile_id, tenant_id)
    return {"success": True, "profile": updated_profile}

@app.post("/api/v1/crm/profiles/{profile_id}/notes")
@app.post("/api/crm/profiles/{profile_id}/notes")
async def add_tenant_crm_note(
    profile_id: str,
    req: CRMNoteAddRequest,
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    clerk_user_id, tenant_id = context
    profile = await get_crm_profile_by_id(profile_id, tenant_id)
    if not profile:
        raise HTTPException(status_code=404, detail="CRM profile not found.")

    activity = await add_crm_activity_record(tenant_id, profile_id, "note_added", "Team Note Added", req.note)
    return {"success": True, "activity": activity}

@app.delete("/api/v1/crm/profiles/{profile_id}")
@app.delete("/api/crm/profiles/{profile_id}")
async def delete_tenant_crm_profile(profile_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    success = await delete_crm_profile_record(profile_id, tenant_id, user_id=clerk_user_id)
    if not success:
        raise HTTPException(status_code=404, detail="CRM profile not found.")
    return {"success": True, "message": "CRM profile deleted successfully."}
from backend.app.db.database import (
    rent_phone_number_record,
    get_phone_numbers_for_tenant,
    assign_phone_number_to_agent,
    delete_phone_number_record,
    create_sip_trunk_record,
    get_sip_trunks_for_tenant,
    delete_sip_trunk_record,
    provision_phone_number_record,
    get_user_organization_role,
    get_phone_number_by_digits,
    check_and_use_test_call_allowance,
    get_test_call_allowance_remaining,
    create_call_usage
)
from backend.app.services.telephony_provider import (
    get_telephony_provider,
    TelephonyConfigurationError
)
from fastapi.responses import JSONResponse, Response

class TelephonyRentRequest(BaseModel):
    phoneNumber: str
    friendlyName: Optional[str] = None
    provider: Optional[str] = "twilio"

class TelephonyAssignRequest(BaseModel):
    phoneId: str
    agentId: Optional[str] = None

class SIPTrunkCreateRequest(BaseModel):
    name: str
    outboundAddress: str
    username: Optional[str] = None
    authRealm: Optional[str] = None

class PhoneNumberProvisionRequest(BaseModel):
    phoneNumber: str
    friendlyName: Optional[str] = None
    country: Optional[str] = "US"
    areaCode: Optional[str] = None
    numberType: Optional[str] = "local"
    voiceEnabled: Optional[bool] = True
    smsEnabled: Optional[bool] = True
    agentId: Optional[str] = None

def verify_twilio_signature(url: str, params: dict, signature: str, auth_token: str) -> bool:
    import hmac
    import hashlib
    import base64
    s = url
    for k in sorted(params.keys()):
        s += k + params[k]
    mac = hmac.new(auth_token.encode('utf-8'), s.encode('utf-8'), hashlib.sha1)
    computed = base64.b64encode(mac.digest()).decode('utf-8')
    return hmac.compare_digest(computed, signature)



@app.get("/api/v1/phone-numbers/available")
@app.get("/api/phone-numbers/available")
async def search_available_phone_numbers(
    country: str = "US",
    region: Optional[str] = None,
    city: Optional[str] = None,
    area_code: Optional[str] = None,
    number_type: str = "local",
    capabilities: Optional[str] = None,
    search: Optional[str] = None,
    page: int = 1,
    page_size: int = 25,
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    clerk_user_id, tenant_id = context
    try:
        provider = await get_telephony_provider(str(tenant_id))

        res_data = await provider.search_numbers(
            country=country,
            area_code=area_code,
            number_type=number_type,
            search=search,
            page=page,
            page_size=page_size
        )

        # Enrich search numbers with qeta pricing
        p_class = provider.__class__.__name__.lower()
        provider_name = "vobiz"
        if "twilio" in p_class:
            provider_name = "twilio"
        elif "telnyx" in p_class:
            provider_name = "telnyx"
        elif "plivo" in p_class:
            provider_name = "plivo"
        pricing_rule = None

        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                """SELECT provider_cost_monthly, qeta_price_monthly, setup_cost, currency 
                   FROM phone_number_pricing 
                   WHERE provider = ? AND country = ? AND number_type = ? AND active = 1""",
                (provider_name, country.upper(), number_type)
            ) as cursor:
                pricing_rule = await cursor.fetchone()

        # Fallback pricing if DB rule not found yet (shouldn't happen after init_db seeding)
        DEFAULT_PRICING = {
            "IN": {"qeta_price_monthly": 799.00, "setup_cost": 0, "currency": "INR"},
            "US": {"qeta_price_monthly": 2.00, "setup_cost": 0, "currency": "USD"},
            "GB": {"qeta_price_monthly": 3.00, "setup_cost": 0, "currency": "USD"},
        }
        if not pricing_rule:
            defaults = DEFAULT_PRICING.get(country.upper(), {"qeta_price_monthly": 5.00, "setup_cost": 0, "currency": "USD"})
            pricing_rule = {"qeta_price_monthly": defaults["qeta_price_monthly"], "setup_cost": defaults["setup_cost"], "currency": defaults["currency"]}

        enriched_items = []
        for n in res_data.get("items", []):
            enriched_items.append({
                "id": n["id"],
                "phone_number": n["phone_number"],
                "country": n["country"],
                "region": n.get("region"),
                "city": n.get("city"),
                "area_code": n.get("area_code"),
                "number_type": n["number_type"],
                "voice_enabled": n.get("voice_enabled", True),
                "sms_enabled": n.get("sms_enabled", False),
                "inbound_enabled": True,
                "outbound_enabled": True,
                "monthly_price": pricing_rule["qeta_price_monthly"],
                "setup_cost": pricing_rule["setup_cost"],
                "currency": pricing_rule["currency"],
                "availability": "available"
            })
        return {
            "success": True,
            "numbers": enriched_items,
            "page": res_data.get("page", page),
            "per_page": res_data.get("per_page", page_size),
            "total": res_data.get("total", len(enriched_items))
        }
    except TelephonyConfigurationError as e:
        return JSONResponse(
            status_code=503,
            content={
                "error": "TELEPHONY_NOT_CONFIGURED",
                "message": "Real telephony provider credentials are required to provision real numbers."
            }
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/api/v1/phone-numbers/provision")
@app.post("/api/phone-numbers/provision")
async def provision_new_phone_number(
    req: PhoneNumberProvisionRequest,
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    clerk_user_id, tenant_id = context
    
    # Verify owner/admin role context
    role = await get_user_organization_role(clerk_user_id, tenant_id)
    if role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Only organization owners or administrators can provision phone numbers.")

    # Idempotence: Check if the number is already active for this organization
    existing_numbers = await get_phone_numbers_for_tenant(tenant_id)
    for num in existing_numbers:
        if num["phone_number"] == req.phoneNumber:
            return {"success": True, "number": num}

    try:
        provider = await get_telephony_provider(str(tenant_id))

        
        # Provision phone number
        purchase_info = await provider.provision_number(
            phone_number=req.phoneNumber,
            country=req.country,
            organization_id=tenant_id
        )
        
        # Configure Webhook
        base_url = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")
        webhook_url = f"{base_url}/api/v1/telephony/webhooks/incoming"
        await provider.configure_webhook(
            provider_number_id=purchase_info["provider_number_id"],
            webhook_url=webhook_url
        )
        
        # Enforce KYC regulations (IN local DIDs)
        initial_provisioning_status = "PROVISIONING" if req.country.upper() == "IN" else "ACTIVE"
        
        # Save to database
        number_rec = await provision_phone_number_record(
            tenant_id=tenant_id,
            phone_number=purchase_info["phone_number"],
            friendly_name=req.friendlyName or purchase_info.get("friendly_name"),
            provider=purchase_info["provider"],
            provider_number_id=purchase_info["provider_number_id"],
            country=req.country,
            area_code=req.areaCode or req.phoneNumber[2:5],
            number_type=req.numberType,
            voice_enabled=purchase_info.get("voice_enabled", True),
            sms_enabled=purchase_info.get("sms_enabled", True),
            inbound_enabled=True,
            outbound_enabled=True,
            status="active",
            provisioning_status=initial_provisioning_status,
            user_id=clerk_user_id
        )
        
        # Optionally assign to agent immediately if KYC is approved
        if req.agentId and initial_provisioning_status == "ACTIVE":
            await assign_phone_number_to_agent(number_rec["id"], tenant_id, req.agentId)
            number_rec["assigned_agent_id"] = req.agentId
            
        return {"success": True, "number": number_rec}
    except TelephonyConfigurationError as e:
        return JSONResponse(
            status_code=503,
            content={
                "error": "TELEPHONY_NOT_CONFIGURED",
                "message": "Real telephony provider credentials are required to provision real numbers."
            }
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.delete("/api/v1/phone-numbers/{number_id}")
@app.delete("/api/phone-numbers/{number_id}")
async def release_phone_number(
    number_id: str,
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    clerk_user_id, tenant_id = context
    
    # Retrieve number to check ownership
    existing_numbers = await get_phone_numbers_for_tenant(tenant_id)
    number_rec = None
    for num in existing_numbers:
        if num["id"] == number_id:
            number_rec = num
            break
    if not number_rec:
        raise HTTPException(status_code=404, detail="Phone number not found or access denied.")
        
    # Verify owner/admin role context
    role = await get_user_organization_role(clerk_user_id, tenant_id)
    if role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Only organization owners or administrators can release phone numbers.")

    # Release from provider
    try:
        provider = await get_telephony_provider(str(tenant_id))

        if number_rec.get("provider_number_id"):
            await provider.release_number(number_rec["provider_number_id"])
    except Exception as e:
        logger.warning(f"Error releasing number from provider: {e}")

    # Mark RELEASED in DB
    await delete_phone_number_record(number_id, tenant_id, user_id=clerk_user_id)
    return {"success": True, "message": "Phone number released successfully."}

class TelephonyProviderConnectRequest(BaseModel):
    provider: str
    credentials: Dict[str, Any]

@app.get("/api/v1/telephony/provider")
async def get_tenant_telephony_provider(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    from backend.app.db.database import get_telephony_connection
    from backend.app.core.security import decrypt_data
    import json

    conn = await get_telephony_connection(tenant_id)
    if not conn or conn.get("status") != "connected":
        return {
            "connected": False,
            "provider": None,
            "status": "disconnected",
            "last_verified_at": None,
            "credentials": None
        }

    # Mask credentials for display
    auth_id = ""
    sandbox_mode = True
    try:
        decrypted = decrypt_data(conn["encrypted_credentials"])
        creds = json.loads(decrypted)
        raw_auth_id = creds.get("auth_id", "")
        sandbox_mode = creds.get("sandbox_mode", True)
        if raw_auth_id:
            auth_id = raw_auth_id[:3] + "••••" if len(raw_auth_id) > 3 else "••••"
    except Exception:
        pass

    return {
        "connected": True,
        "provider": conn["provider"],
        "status": conn["status"],
        "last_verified_at": conn["last_verified_at"],
        "credentials": {
            "auth_id": auth_id,
            "sandbox_mode": sandbox_mode
        }
    }

@app.post("/api/v1/telephony/provider/connect")
async def connect_tenant_telephony_provider(
    req: TelephonyProviderConnectRequest,
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    clerk_user_id, tenant_id = context
    # Verify owner/admin role context
    role = await get_user_organization_role(clerk_user_id, tenant_id)
    if role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Only organization owners or administrators can connect phone providers.")

    provider_name = req.provider.lower()
    if provider_name != "vobiz":
        raise HTTPException(status_code=422, detail="Only Vobiz provider is supported at this time.")

    auth_id = req.credentials.get("auth_id", "").strip()
    auth_token = req.credentials.get("auth_token", "").strip()
    sandbox_mode = req.credentials.get("sandbox_mode", True)

    if not auth_id or not auth_token:
        raise HTTPException(status_code=422, detail="auth_id and auth_token credentials are required.")

    # Connection Verification: Verify Vobiz connection credentials
    try:
        from backend.app.services.telephony_provider import VobizTelephonyProvider
        provider_inst = VobizTelephonyProvider(auth_id=auth_id, auth_token=auth_token, sandbox_mode=sandbox_mode)
        # Test request using search_numbers
        await provider_inst.search_numbers(country="IN", page=1, page_size=1)

    except Exception as e:
        logger.error(f"Failed to verify provider connection for org {tenant_id}: {e}")
        raise HTTPException(status_code=400, detail="Unable to connect to Vobiz. Please check your credentials.")

    # Encrypt credentials securely
    from backend.app.core.security import encrypt_data
    import json
    creds_json = json.dumps({
        "auth_id": auth_id,
        "auth_token": auth_token,
        "sandbox_mode": sandbox_mode
    })
    encrypted = encrypt_data(creds_json)

    # Save connection to DB
    from backend.app.db.database import save_telephony_connection
    saved = await save_telephony_connection(tenant_id, provider_name, "connected", encrypted)
    return {"success": True, "message": "Vobiz connected successfully", "connection": saved}

@app.post("/api/v1/telephony/provider/disconnect")
async def disconnect_tenant_telephony_provider(
    force: bool = False,
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    clerk_user_id, tenant_id = context
    # Verify owner/admin role context
    role = await get_user_organization_role(clerk_user_id, tenant_id)
    if role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Only organization owners or administrators can disconnect phone providers.")

    # Check for active phone numbers
    from backend.app.db.database import get_phone_numbers_for_tenant, disconnect_telephony_connection
    numbers = await get_phone_numbers_for_tenant(tenant_id)
    active_numbers = [n for n in numbers if n.get("status") == "active"]
    if active_numbers and not force:
        raise HTTPException(
            status_code=400,
            detail="These phone numbers are currently active. Disconnecting the provider may stop calling."
        )

    await disconnect_telephony_connection(tenant_id)
    return {"success": True, "message": "Phone provider disconnected successfully."}

@app.get("/api/v1/telephony/numbers")

@app.get("/api/telephony/numbers")
async def list_tenant_phone_numbers(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    numbers = await get_phone_numbers_for_tenant(tenant_id)
    return {"success": True, "numbers": numbers}

@app.post("/api/v1/telephony/numbers/rent")
@app.post("/api/telephony/numbers/rent")
async def rent_tenant_phone_number(req: TelephonyRentRequest, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    number = await rent_phone_number_record(
        tenant_id=tenant_id,
        phone_number=req.phoneNumber,
        friendly_name=req.friendlyName,
        provider=req.provider or "twilio",
        user_id=clerk_user_id
    )
    return {"success": True, "number": number}

@app.post("/api/v1/telephony/numbers/assign")
@app.post("/api/telephony/numbers/assign")
async def assign_tenant_phone_number(req: TelephonyAssignRequest, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    await assign_phone_number_to_agent(req.phoneId, tenant_id, req.agentId)
    return {"success": True, "message": "Phone number assigned to agent."}

@app.delete("/api/v1/telephony/numbers/{number_id}")
@app.delete("/api/telephony/numbers/{number_id}")
async def release_tenant_phone_number(number_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    # Redirect to the new soft release endpoint
    return await release_phone_number(number_id, context)

@app.post("/api/v1/telephony/webhooks/incoming")
@app.post("/api/telephony/webhooks/incoming")
async def incoming_call_webhook(request: Request):
    content_type = request.headers.get("content-type", "")
    body_bytes = await request.body()
    to_number = None
    from_number = None
    call_sid = None
    form_data = {}

    if "application/json" in content_type:
        try:
            data = json.loads(body_bytes.decode('utf-8')) if body_bytes else {}
        except Exception:
            data = {}
        to_number = data.get("to") or data.get("To")
        from_number = data.get("from") or data.get("From")
        call_sid = data.get("call_sid") or data.get("CallSid") or data.get("id")
    else:
        import urllib.parse
        form_data = dict(urllib.parse.parse_qsl(body_bytes.decode('utf-8'))) if body_bytes else {}
        to_number = form_data.get("To") or form_data.get("to")
        from_number = form_data.get("From") or form_data.get("from")
        call_sid = form_data.get("CallSid") or form_data.get("call_sid")

    # Vobiz Signature Verification
    vobiz_secret = os.getenv("VOBIZ_WEBHOOK_SECRET")
    vobiz_signature = request.headers.get("X-Vobiz-Signature")
    if vobiz_secret and vobiz_signature:
        import hmac
        import hashlib
        import base64
        mac = hmac.new(vobiz_secret.encode('utf-8'), body_bytes, hashlib.sha256)
        computed = base64.b64encode(mac.digest()).decode('utf-8')
        if not hmac.compare_digest(computed, vobiz_signature):
            logger.error("Vobiz webhook signature verification failed.")
            raise HTTPException(status_code=403, detail="Invalid Vobiz signature.")

    # Twilio signature verification
    signature = request.headers.get("X-Twilio-Signature")
    twilio_auth_token = os.getenv("TWILIO_AUTH_TOKEN")
    if twilio_auth_token and signature and not vobiz_signature:
        raw_url = str(request.url)
        params = {k: v for k, v in form_data.items()}
        forwarded_proto = request.headers.get("x-forwarded-proto", "http")
        if forwarded_proto == "https" and raw_url.startswith("http://"):
            raw_url = raw_url.replace("http://", "https://", 1)
        if not verify_twilio_signature(raw_url, params, signature, twilio_auth_token):
            logger.error("Twilio webhook signature verification failed.")
            raise HTTPException(status_code=403, detail="Invalid Twilio signature.")
                
    if not to_number:
        return Response(content="<Response><Reject /></Response>", media_type="application/xml")
        
    number_rec = await get_phone_number_by_digits(to_number)
    if not number_rec or number_rec.get("status") != "active":
        logger.warning(f"Inbound call to unassigned/inactive number: {to_number}")
        return Response(content="<Response><Reject /></Response>", media_type="application/xml")

    # Enforce regulatory KYC blockages (e.g. IN local numbers must be APPROVED)
    if number_rec.get("kyc_status", "APPROVED") != "APPROVED":
        logger.warning(f"Inbound call to {to_number} rejected due to KYC status: {number_rec.get('kyc_status')}")
        return Response(content="<Response><Reject /></Response>", media_type="application/xml")
        
    organization_id = number_rec.get("organization_id") or number_rec.get("tenant_id")
    agent_id = number_rec.get("assigned_agent_id")
    if not agent_id:
        logger.warning(f"Inbound number {to_number} has no assigned agent.")
        return Response(content="<Response><Reject /></Response>", media_type="application/xml")
        
    agent = await get_agent_by_id(agent_id, tenant_id=organization_id)
    if not agent or agent.get("status", "").lower() == "paused":
        logger.warning(f"Inbound agent {agent_id} is inactive or not found.")
        return Response(content="<Response><Reject /></Response>", media_type="application/xml")
        
    room_name = f"inbound-{to_number.replace('+', '')}-{random.randint(1000, 9999)}"
    voice_used = agent.get("voice_id") or agent.get("voice_used") or "aura-asteria-en"
    voice_provider = agent.get("voice_provider") or "deepgram"
    model_used = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    
    url = os.getenv("LIVEKIT_URL")
    api_key = os.getenv("LIVEKIT_API_KEY")
    api_secret = os.getenv("LIVEKIT_API_SECRET")
    if not (url and api_key and api_secret):
        logger.error("LiveKit credentials missing for inbound routing.")
        return Response(content="<Response><Reject /></Response>", media_type="application/xml")
        
    try:
        lk_api = api.LiveKitAPI(url=url, api_key=api_key, api_secret=api_secret)
        dispatch_metadata = json.dumps({
            "phone_number": from_number,
            "agent_id": agent_id,
            "tenant_id": organization_id,
            "is_inbound": True,
            "voice_id": voice_used,
            "voice_provider": voice_provider,
            "model_provider": "groq"
        })
        dispatch_req = api.CreateAgentDispatchRequest(
            agent_name="outbound-caller",
            room=room_name,
            metadata=dispatch_metadata
        )
        await lk_api.agent_dispatch.create_dispatch(dispatch_req)
        await lk_api.aclose()
        logger.info(f"Dispatched inbound agent to room {room_name} for call from {from_number}")
    except Exception as ex:
        logger.error(f"Failed to dispatch agent for inbound call: {ex}")
        return Response(content="<Response><Reject /></Response>", media_type="application/xml")
        
    sip_domain = os.getenv("VOBIZ_SIP_DOMAIN") or "sip.livekit.cloud"
    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Dial>
        <Sip>sip:{room_name}@{sip_domain}</Sip>
    </Dial>
</Response>"""
    return Response(content=twiml, media_type="application/xml")

@app.post("/api/v1/telephony/webhooks/status")
@app.post("/api/telephony/webhooks/status")
async def telephony_status_webhook(request: Request):
    form_data = await request.form()
    call_sid = form_data.get("CallSid")
    call_duration = form_data.get("CallDuration")
    to_number = form_data.get("To")
    from_number = form_data.get("From")
    
    if call_sid and call_duration:
        duration_sec = float(call_duration)
        num_rec = await get_phone_number_by_digits(to_number or "")
        if num_rec:
            org_id = num_rec.get("organization_id") or num_rec.get("tenant_id")
            phone_id = num_rec["id"]
            agent_id = num_rec.get("assigned_agent_id")
            await create_call_usage(
                organization_id=org_id,
                phone_number_id=phone_id,
                agent_id=agent_id,
                call_id=call_sid,
                provider=num_rec.get("provider", "twilio"),
                duration_seconds=duration_sec
            )
            await record_audit_event(
                tenant_id=org_id,
                user_id=None,
                target_id=call_sid,
                action="telephony.call_completed",
                metadata={"duration_seconds": duration_sec, "phone": to_number}
            )
    return Response(content="OK", media_type="text/plain")

@app.get("/api/v1/telephony/sip-trunks")
@app.get("/api/telephony/sip-trunks")
async def list_tenant_sip_trunks(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    trunks = await get_sip_trunks_for_tenant(tenant_id)
    return {"success": True, "trunks": trunks}

@app.post("/api/v1/telephony/sip-trunks")
@app.post("/api/telephony/sip-trunks")
async def create_tenant_sip_trunk(req: SIPTrunkCreateRequest, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    trunk = await create_sip_trunk_record(
        tenant_id=tenant_id,
        name=req.name,
        outbound_address=req.outboundAddress,
        username=req.username,
        auth_realm=req.authRealm,
        user_id=clerk_user_id
    )
    return {"success": True, "trunk": trunk}

@app.delete("/api/v1/telephony/sip-trunks/{trunk_id}")
@app.delete("/api/telephony/sip-trunks/{trunk_id}")
async def delete_tenant_sip_trunk(trunk_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    success = await delete_sip_trunk_record(trunk_id, tenant_id, user_id=clerk_user_id)
    if not success:
        raise HTTPException(status_code=404, detail="SIP trunk not found.")
    return {"success": True, "message": "SIP trunk deleted successfully."}

from backend.app.services.telemetry_service import telemetry_service
from backend.app.db.database import (
    record_turn_telemetry,
    get_telemetry_summary_for_tenant,
    get_turn_telemetry_logs_for_tenant,
    get_latest_agent_health_audit
)

class TurnTelemetryIngestRequest(BaseModel):
    roomName: str
    turnId: Optional[str] = None
    sttMs: Optional[float] = 0.0
    llmMs: Optional[float] = 0.0
    ttsMs: Optional[float] = 0.0
    ttftMs: Optional[float] = 0.0
    ttsSynthesisMs: Optional[float] = 0.0
    vadMs: Optional[float] = 0.0
    interrupted: Optional[int] = 0
    errorOccurred: Optional[int] = 0

@app.get("/api/v1/analytics/telemetry/summary")
@app.get("/api/analytics/telemetry/summary")
async def get_tenant_telemetry_summary(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    summary = await get_telemetry_summary_for_tenant(tenant_id)
    return {"success": True, "summary": summary}

@app.get("/api/v1/analytics/telemetry/turns")
@app.get("/api/analytics/telemetry/turns")
async def get_tenant_telemetry_turns(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    turns = await get_turn_telemetry_logs_for_tenant(tenant_id, limit=50)
    return {"success": True, "turns": turns}

@app.post("/api/v1/analytics/telemetry/turns")
@app.post("/api/analytics/telemetry/turns")
async def ingest_turn_telemetry(req: TurnTelemetryIngestRequest, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    await record_turn_telemetry(
        tenant_id=tenant_id,
        room_name=req.roomName,
        turn_id=req.turnId,
        stt_ms=req.sttMs or 0.0,
        llm_ms=req.llmMs or 0.0,
        tts_ms=req.ttsMs or 0.0,
        ttft_ms=req.ttftMs or 0.0,
        tts_synthesis_ms=req.ttsSynthesisMs or 0.0,
        vad_ms=req.vadMs or 0.0,
        interrupted=req.interrupted or 0,
        error_occurred=req.errorOccurred or 0
    )
    return {"success": True, "message": "Telemetry logged."}

@app.post("/api/v1/analytics/agents/{agent_id}/audit")
@app.post("/api/analytics/agents/{agent_id}/audit")
async def trigger_agent_health_audit(agent_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    agent_obj = await resolve_target_agent(agent_id, tenant_id, clerk_user_id)
    real_agent_id = agent_obj["id"] if agent_obj else agent_id
    audit = await telemetry_service.run_agent_health_audit(tenant_id, real_agent_id)
    return {"success": True, "audit": audit}

@app.get("/api/v1/analytics/agents/{agent_id}/audit")
@app.get("/api/analytics/agents/{agent_id}/audit")
async def get_agent_health_audit(agent_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    agent_obj = await resolve_target_agent(agent_id, tenant_id, clerk_user_id)
    real_agent_id = agent_obj["id"] if agent_obj else agent_id
    audit = await get_latest_agent_health_audit(tenant_id, real_agent_id)
    if not audit:
        audit = await telemetry_service.run_agent_health_audit(tenant_id, real_agent_id)
    return {"success": True, "audit": audit}

@app.get("/api/v1/campaigns/analytics")
async def fetch_campaigns_analytics(tenant_id: str = Depends(get_tenant_id)):
    calls = await get_all_calls(tenant_id=tenant_id)
    campaign_calls = [c for c in calls if c.get("direction") == "outbound"]
    
    total = len(campaign_calls)
    connected = sum(1 for c in campaign_calls if c.get("status") == "completed")
    failed = sum(1 for c in campaign_calls if c.get("status") == "failed")
    total_dur = sum(float(c.get("duration_seconds") or 0) for c in campaign_calls)
    avg_dur = round(total_dur / connected) if connected > 0 else 0
    
    return {
        "success": True,
        "metrics": {
            "totalCallsPlaced": total,
            "connectedCalls": connected,
            "failedCalls": failed,
            "avgDuration": avg_dur,
            "retryMetrics": {
                "succeededFirstAttempt": round(connected * 0.7),
                "succeededSecondAttempt": round(connected * 0.2),
                "succeededThirdAttempt": round(connected * 0.1)
            }
        }
    }

class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, List[WebSocket]] = {}

    async def connect(self, tenant_id: str, websocket: WebSocket):
        await websocket.accept()
        if tenant_id not in self.active_connections:
            self.active_connections[tenant_id] = []
        self.active_connections[tenant_id].append(websocket)

    def disconnect(self, tenant_id: str, websocket: WebSocket):
        if tenant_id in self.active_connections:
            try:
                self.active_connections[tenant_id].remove(websocket)
            except ValueError:
                pass

    async def broadcast_to_tenant(self, tenant_id: str, message: dict):
        if tenant_id in self.active_connections:
            for connection in self.active_connections[tenant_id]:
                try:
                    await connection.send_json(message)
                except Exception:
                    pass

manager = ConnectionManager()

@app.websocket("/api/v1/liveops/ws/{tenant_id}")
async def websocket_endpoint(websocket: WebSocket, tenant_id: str):
    await manager.connect(tenant_id, websocket)
    try:
        while True:
            # Receive text or keep-alive pings
            data = await websocket.receive_text()
            # Simple ping-pong keepalive
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        manager.disconnect(tenant_id, websocket)

class LiveOpsEvent(BaseModel):
    roomName: str
    event: str # "call_started", "transcript_update", "call_ended"
    data: dict

@app.post("/api/v1/liveops/event")
async def post_liveops_event(req: LiveOpsEvent, tenant_id: str = Depends(get_tenant_id)):
    await manager.broadcast_to_tenant(tenant_id, {
        "roomName": req.roomName,
        "event": req.event,
        "data": req.data
    })
    return {"success": True}

@app.post("/api/v1/billing/webhook")
async def stripe_billing_webhook(request: Request):
    payload = await request.body()
    try:
        event = json.loads(payload)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload.")
        
    event_type = event.get("type")
    if event_type == "checkout.session.completed":
        session = event.get("data", {}).get("object", {})
        client_ref = session.get("client_reference_id") or "d3b07384-d113-4ec8-a5f1-841804180418"
        logger.info(f"[STRIPE] checkout session completed for tenant: {client_ref}")
    elif event_type == "invoice.payment_succeeded":
        invoice = event.get("data", {}).get("object", {})
        logger.info(f"[STRIPE] invoice payment succeeded: {invoice.get('id')}")
        
    return {"success": True, "message": "Event processed successfully."}

# ==========================================
# PHASE 8 — REAL TEST CALL & READINESS CHECK
# ==========================================

from backend.app.db.database import (
    get_dnc_list,
    add_dnc_number,
    remove_dnc_number,
    is_phone_dnc,
    create_api_key_record,
    get_api_keys_for_tenant,
    revoke_api_key_record,
    check_calendar_slot_availability,
    create_calendar_event_record,
    import_normalized_contacts,
    get_tenant_billing_usage,
    update_call_outcome_and_score,
    record_test_call_record,
    normalize_phone_number,
    create_test_call_session,
    update_test_call_session,
    save_test_call_transcript,
    get_test_call_session,
    get_test_call_sessions,
    update_organization_profile,
    get_organization_profile,
    delete_test_call_allowance
)

class TestCallRequest(BaseModel):
    phoneNumber: str
    companyName: str
    companyDescription: Optional[str] = None
    companyNotes: Optional[str] = None
    saveToProfile: Optional[bool] = False

@app.get("/api/v1/phone-numbers/allowance")
@app.get("/api/phone-numbers/allowance")
async def get_test_call_allowance_status(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    remaining = await get_test_call_allowance_remaining(tenant_id, clerk_user_id)
    return {"remaining": remaining}

@app.post("/api/v1/agents/{agent_id}/test-call")
@app.post("/api/agents/{agent_id}/test-call")
async def execute_agent_free_test_call(
    agent_id: str,
    req: TestCallRequest,
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    clerk_user_id, tenant_id = context
    agent = await resolve_target_agent(agent_id, tenant_id, clerk_user_id)
    if not agent:
        raise HTTPException(status_code=404, detail="AI Employee not found.")
    target_agent_id = agent["id"]

    # 1. Normalize and validate phone number
    normalized_phone = normalize_phone_number(req.phoneNumber)
    if not normalized_phone:
        raise HTTPException(status_code=400, detail="Invalid phone number format. Must be in E.164 format (e.g. +91XXXXXXXXXX or +1XXXXXXXXXX).")

    # 2. Verify telephony provider is configured
    try:
        provider_inst = await get_telephony_provider(str(tenant_id))

    except TelephonyConfigurationError as e:
        return JSONResponse(
            status_code=503,
            content={
                "error": "Real test calling is not configured yet.",
                "message": "Real test calling is not configured yet. Please contact the Qeta administrator."
            }
        )

    # 3. Check and consume test call allowance (1 free test call per-user in organization)
    import uuid
    session_id = f"test_{uuid.uuid4().hex[:8]}"
    allowed = await check_and_use_test_call_allowance(tenant_id, clerk_user_id, session_id, 120.0)
    if not allowed:
        raise HTTPException(status_code=400, detail="You have already used your free test call allowance.")

    # 4. Check DNC List
    if await is_phone_dnc(tenant_id, normalized_phone):
        raise HTTPException(status_code=400, detail="Phone number is on the Do-Not-Call (DNC) suppression list.")

    # 5. Save/overwrite company profile details if user explicitly chose to
    if req.saveToProfile:
        await update_organization_profile(
            tenant_id=tenant_id,
            name=req.companyName,
            description=req.companyDescription or "",
            notes=req.companyNotes or ""
        )

    # 6. Create temporary test session context
    outbound_number = os.getenv("VOBIZ_OUTBOUND_NUMBER") or os.getenv("TWILIO_OUTBOUND_NUMBER") or "+911171366938"
    room_name = f"test-{normalized_phone.replace('+', '')}-{random.randint(1000, 9999)}"
    
    await create_test_call_session(
        session_id=session_id,
        organization_id=tenant_id,
        user_id=clerk_user_id,
        agent_id=target_agent_id,
        destination_phone=normalized_phone,
        company_name=req.companyName,
        company_description=req.companyDescription or "",
        company_notes=req.companyNotes or "",
        source_number=outbound_number,
        status="dialing",
        livekit_room_id=room_name
    )

    # Insert test call into calls table so it shows in Call History and Call Details
    await create_call(
        room_name=room_name,
        phone_number=normalized_phone,
        voice=agent.get("voice_id"),
        model=agent.get("voice_provider") or "deepgram",
        tenant_id=tenant_id,
        agent_id=target_agent_id,
        is_test_call=1
    )

    # 7. Check Deployment credentials
    url = os.getenv("LIVEKIT_URL")
    api_key = os.getenv("LIVEKIT_API_KEY")
    api_secret = os.getenv("LIVEKIT_API_SECRET")
    
    missing_items = []
    if not agent.get("name"): missing_items.append("Agent Name missing")
    if not agent.get("voice_id"): missing_items.append("Voice ID missing")
    if not (url and api_key and api_secret): missing_items.append("LiveKit API credentials missing")
    if not (os.getenv("GROQ_API_KEY") or os.getenv("OPENAI_API_KEY")): missing_items.append("LLM provider credentials missing")

    if missing_items:
        # If not ready, delete trial allowance consumption so the user isn't charged/blocked
        await delete_test_call_allowance(tenant_id, clerk_user_id)
        await update_test_call_session(session_id=session_id, status="failed")
        return {
            "success": False,
            "isReady": False,
            "missingItems": missing_items,
            "message": "AI Employee is not ready for deployment."
        }

    # 8. Dispatch LiveKit test call session
    try:
        # Pass only session identifiers to ensure multi-tenant security
        dispatch_metadata = json.dumps({
            "test_call_session_id": session_id,
            "organization_id": tenant_id,
            "agent_id": target_agent_id
        })
        
        lk_api = api.LiveKitAPI(url=url, api_key=api_key, api_secret=api_secret)
        dispatch_req = api.CreateAgentDispatchRequest(
            agent_name="outbound-caller",
            room=room_name,
            metadata=dispatch_metadata
        )
        await lk_api.agent_dispatch.create_dispatch(dispatch_req)
        await lk_api.aclose()
        logger.info(f"Dispatched 2-minute test call {session_id} to {normalized_phone} with room {room_name}")
    except Exception as ex:
        logger.error(f"LiveKit dispatch failed: {ex}")
        await delete_test_call_allowance(tenant_id, clerk_user_id)
        await update_test_call_session(session_id=session_id, status="failed")
        raise HTTPException(status_code=400, detail=f"LiveKit Telephony dispatch failed: {str(ex)}")

    # 9. Dial out via telecom provider
    try:
        sip_domain = os.getenv("VOBIZ_SIP_DOMAIN") or "sip.livekit.cloud"
        await provider_inst.make_call(
            from_number=outbound_number,
            to_number=normalized_phone,
            sip_uri=f"sip:{room_name}@{sip_domain}"
        )
        logger.info(f"[TEST_CALL] Placed real carrier call from {outbound_number} to {normalized_phone}")
    except Exception as e:
        logger.error(f"[TEST_CALL] Telephony provider make_call failed: {e}")
        await delete_test_call_allowance(tenant_id, clerk_user_id)
        await update_test_call_session(session_id=session_id, status="failed")
        raise HTTPException(status_code=500, detail=f"Telephony provider failed to initiate outbound call: {str(e)}")

    return {
        "success": True,
        "isReady": True,
        "sessionId": session_id,
        "roomName": room_name,
        "testCall": {
            "id": session_id,
            "call_id": room_name,
            "destination_phone": normalized_phone,
            "status": "dialing",
            "is_test_call": True,
            "created_at": datetime.now().isoformat()
        }
    }

@app.get("/api/v1/test-call/sessions/{session_id}")
async def get_test_call_session_details(
    session_id: str,
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    clerk_user_id, tenant_id = context
    session = await get_test_call_session(session_id, tenant_id)
    if not session:
        raise HTTPException(status_code=404, detail="Test call session not found.")
    return session

@app.get("/api/v1/test-call/sessions")
async def get_all_test_call_sessions(
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    clerk_user_id, tenant_id = context
    sessions = await get_test_call_sessions(tenant_id)
    return {"success": True, "sessions": sessions}

# ==========================================
# PHASE 8 — DNC SUPPRESSION LIST ENDPOINTS
# ==========================================

class DNCAddRequest(BaseModel):
    phoneNumber: str
    reason: Optional[str] = "opt_out"

@app.get("/api/v1/dnc")
@app.get("/api/dnc")
async def list_tenant_dnc_numbers(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    dnc_list = await get_dnc_list(tenant_id)
    return {"success": True, "suppressionList": dnc_list}

@app.post("/api/v1/dnc")
@app.post("/api/dnc")
async def add_tenant_dnc_number(req: DNCAddRequest, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    item = await add_dnc_number(tenant_id, req.phoneNumber, req.reason or "opt_out")
    return {"success": True, "dnc": item}

@app.delete("/api/v1/dnc/{dnc_id}")
@app.delete("/api/dnc/{dnc_id}")
async def remove_tenant_dnc_number(dnc_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    success = await remove_dnc_number(dnc_id, tenant_id)
    if not success:
        raise HTTPException(status_code=404, detail="DNC record not found.")
    return {"success": True, "message": "Removed from DNC suppression list."}

# ==========================================
# PHASE 8 — API KEYS ENDPOINTS
# ==========================================

class APIKeyCreateRequest(BaseModel):
    name: str
    scopes: Optional[List[str]] = ["agents:read", "calls:read", "contacts:read"]

@app.get("/api/v1/settings/api-keys")
@app.get("/api/settings/api-keys")
async def list_tenant_api_keys(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    keys = await get_api_keys_for_tenant(tenant_id)
    return {"success": True, "apiKeys": keys}

@app.post("/api/v1/settings/api-keys")
@app.post("/api/settings/api-keys")
async def create_tenant_api_key(req: APIKeyCreateRequest, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    key = await create_api_key_record(tenant_id, req.name, req.scopes)
    return {"success": True, "apiKey": key}

@app.delete("/api/v1/settings/api-keys/{key_id}")
@app.delete("/api/settings/api-keys/{key_id}")
async def revoke_tenant_api_key(key_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    success = await revoke_api_key_record(key_id, tenant_id)
    if not success:
        raise HTTPException(status_code=404, detail="API Key not found.")
    return {"success": True, "message": "API key revoked."}

# ==========================================
# PHASE 8 — CONTACT IMPORT ENDPOINTS
# ==========================================

class BulkContactImportRequest(BaseModel):
    contacts: List[Dict[str, Any]]

@app.post("/api/v1/contacts/import")
@app.post("/api/contacts/import")
async def import_contacts_endpoint(req: BulkContactImportRequest, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    report = await import_normalized_contacts(tenant_id, req.contacts, user_id=clerk_user_id)
    return {"success": True, "report": report}

@app.post("/api/v1/contacts/google-sheets/import")
@app.post("/api/contacts/google-sheets/import")
async def import_google_sheets_contacts(req: BulkContactImportRequest, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    report = await import_normalized_contacts(tenant_id, req.contacts, user_id=clerk_user_id)
    report["source"] = "google_sheets"
    return {"success": True, "report": report}

# ==========================================
# PHASE 8 — CALL DETAIL & OUTCOME CLASSIFIER
# ==========================================

class CallClassifyRequest(BaseModel):
    outcome: str
    leadScore: Optional[int] = 50

@app.get("/api/v1/calls/{call_id}/detail")
@app.get("/api/calls/{call_id}/detail")
async def get_call_detail_view(call_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    calls = await get_all_calls(tenant_id=tenant_id)
    call = next((c for c in calls if c.get("id") == call_id or c.get("room_name") == call_id), None)
    if not call:
        raise HTTPException(status_code=404, detail="Call not found.")

    room_name = call.get("room_name")
    from backend.app.db.database import get_recent_transcripts
    transcripts = await get_recent_transcripts(room_name, limit=50, tenant_id=tenant_id)
    telemetry = await get_turn_telemetry_logs_for_tenant(tenant_id=tenant_id, limit=20)
    room_telemetry = [t for t in telemetry if t.get("room_name") == room_name]

    avg_ttft = sum(t.get("ttft_ms", 0.0) for t in room_telemetry) / max(1, len(room_telemetry)) if room_telemetry else 420.0
    avg_stt = sum(t.get("stt_ms", 0.0) for t in room_telemetry) / max(1, len(room_telemetry)) if room_telemetry else 110.0
    avg_tts = sum(t.get("tts_ms", 0.0) for t in room_telemetry) / max(1, len(room_telemetry)) if room_telemetry else 120.0
    total_resp = avg_stt + avg_ttft + avg_tts

    return {
        "success": True,
        "call": call,
        "transcript": transcripts,
        "latencyMetrics": {
            "sttMs": round(avg_stt, 1),
            "llmTtftMs": round(avg_ttft, 1),
            "ttsSynthesisMs": round(avg_tts, 1),
            "totalResponseMs": round(total_resp, 1),
            "bargesCount": sum(t.get("interrupted", 0) for t in room_telemetry)
        }
    }

@app.post("/api/v1/calls/{call_id}/classify")
@app.post("/api/calls/{call_id}/classify")
async def classify_call_outcome_endpoint(call_id: str, req: CallClassifyRequest, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    res = await update_call_outcome_and_score(call_id, tenant_id, req.outcome, req.leadScore or 50)
    return {"success": True, "outcome": res}

# ==========================================
# PHASE 8 — CALENDAR CONNECTIVITY & BILLING
# ==========================================

class CalendarCheckSlotRequest(BaseModel):
    startTime: str
    endTime: str

@app.post("/api/v1/integrations/calendar/check-availability")
@app.post("/api/integrations/calendar/check-availability")
async def check_calendar_slot_endpoint(req: CalendarCheckSlotRequest, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    is_available = await check_calendar_slot_availability(tenant_id, req.startTime, req.endTime)
    return {
        "success": True,
        "isAvailable": is_available,
        "startTime": req.startTime,
        "endTime": req.endTime,
        "message": "Slot is available for booking." if is_available else "Conflict detected in calendar."
    }

@app.get("/api/v1/billing/usage")
@app.get("/api/billing/usage")
async def get_tenant_billing_usage_endpoint(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    usage = await get_tenant_billing_usage(tenant_id)
    return {"success": True, "usage": usage}
class PhonePricingCreateRequest(BaseModel):
    provider: str
    country: str
    numberType: str
    providerCostMonthly: float
    qetaPriceMonthly: float
    setupCost: Optional[float] = 0.0
    currency: Optional[str] = "INR"

@app.post("/api/v1/phone-numbers/{number_id}/kyc")
@app.post("/api/phone-numbers/{number_id}/kyc")
async def upload_phone_number_kyc(
    number_id: str,
    request: Request,
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    clerk_user_id, tenant_id = context
    
    # Verify ownership
    existing_numbers = await get_phone_numbers_for_tenant(tenant_id)
    number_rec = None
    for num in existing_numbers:
        if num["id"] == number_id:
            number_rec = num
            break
    if not number_rec:
        raise HTTPException(status_code=404, detail="Phone number not found or access denied.")
    
    # Retrieve uploaded file/data
    form_data = await request.form()
    document_type = form_data.get("documentType", "business_license")
    
    # Retrieve file upload
    uploaded_file = form_data.get("file")
    doc_path = f"/kyc/{uuid.uuid4().hex[:8]}_{getattr(uploaded_file, 'filename', 'doc.pdf')}"
    
    docs = json.loads(number_rec.get("kyc_documents") or "[]")
    docs.append({"document_type": document_type, "file_path": doc_path, "uploaded_at": datetime.now().isoformat()})
    
    # Update status in database
    pool = await get_pg_pool()
    if pool:
        async with pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute(f"SET LOCAL app.current_tenant_id = '{tenant_id}'")
                await conn.execute(
                    "UPDATE phone_numbers SET kyc_status = 'APPROVED', provisioning_status = 'ACTIVE', kyc_documents = $1 WHERE id = $2",
                    json.dumps(docs), uuid.UUID(number_id) if len(number_id) == 36 else number_id
                )
    else:
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE phone_numbers SET kyc_status = 'APPROVED', provisioning_status = 'ACTIVE', kyc_documents = ? WHERE id = ?",
                (json.dumps(docs), str(number_id))
            )
            await db.commit()
            
    return {"success": True, "kyc_status": "APPROVED", "message": "KYC document uploaded successfully and approved."}

@app.post("/api/v1/admin/telephony/reconcile")
@app.post("/api/admin/telephony/reconcile")
async def run_admin_telephony_reconciliation(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    role = await get_user_organization_role(clerk_user_id, tenant_id)
    if role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Platform admin privileges required.")
    
    active_numbers = []
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM phone_numbers WHERE status = 'active'") as cursor:
            rows = await cursor.fetchall()
            active_numbers = [dict(r) for r in rows]

    anomalies = []
    for num in active_numbers:
        if num.get("provider_number_id"):
            try:
                provider = await get_telephony_provider(num["organization_id"])
                prov_data = await provider.get_number(num["provider_number_id"])
                if prov_data.get("status") == "released":
                    anomalies.append({
                        "id": num["id"],
                        "phone_number": num["phone_number"],
                        "organization_id": num["organization_id"],
                        "issue": "Qeta says ACTIVE but provider says RELEASED"
                    })
                    # Auto-release in database
                    await delete_phone_number_record(num["id"], num["organization_id"], user_id=clerk_user_id)
            except Exception as e:
                logger.warning(f"Error checking number {num['phone_number']} status: {e}")
            
    return {"success": True, "reconciled_count": len(active_numbers), "anomalies_detected": anomalies}


@app.get("/api/v1/admin/telephony/pricing")
@app.get("/api/admin/telephony/pricing")
async def get_admin_telephony_pricing(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    role = await get_user_organization_role(clerk_user_id, tenant_id)
    if role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Platform admin privileges required.")
        
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM phone_number_pricing") as cursor:
            rows = await cursor.fetchall()
            numbers_pricing = [dict(r) for r in rows]
        async with db.execute("SELECT * FROM call_pricing") as cursor:
            rows = await cursor.fetchall()
            calls_pricing = [dict(r) for r in rows]
            
    return {"phone_pricing": numbers_pricing, "call_pricing": calls_pricing}

@app.post("/api/v1/admin/telephony/pricing")
@app.post("/api/admin/telephony/pricing")
async def create_admin_telephony_pricing(req: PhonePricingCreateRequest, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    role = await get_user_organization_role(clerk_user_id, tenant_id)
    if role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Platform admin privileges required.")
        
    pricing_id = f"p_{req.provider}_{req.country.lower()}_{req.numberType}"
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO phone_number_pricing (
                id, provider, country, number_type, provider_cost_monthly, qeta_price_monthly, setup_cost, currency, active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
            ON CONFLICT(provider, country, number_type) DO UPDATE SET
                provider_cost_monthly = EXCLUDED.provider_cost_monthly,
                qeta_price_monthly = EXCLUDED.qeta_price_monthly,
                setup_cost = EXCLUDED.setup_cost,
                currency = EXCLUDED.currency""",
            (pricing_id, req.provider, req.country.upper(), req.numberType, req.providerCostMonthly, req.qetaPriceMonthly, req.setupCost, req.currency)
        )
        await db.commit()
    return {"success": True, "message": "Pricing rule updated successfully."}

@app.get("/api/v1/admin/telephony/stats")
@app.get("/api/admin/telephony/stats")
async def get_admin_finance_stats(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    role = await get_user_organization_role(clerk_user_id, tenant_id)
    if role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Platform admin privileges required.")
        
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        
        async with db.execute("SELECT SUM(qeta_price_monthly) FROM phone_numbers WHERE status = 'active'") as cursor:
            row = await cursor.fetchone()
            mrr = row[0] or 0.0
            
        async with db.execute("SELECT SUM(provider_cost_monthly) FROM phone_numbers WHERE status = 'active'") as cursor:
            row = await cursor.fetchone()
            mrr_cogs = row[0] or 0.0
            
        async with db.execute("SELECT SUM(provider_cost), SUM(customer_charge), SUM(duration_seconds) FROM call_usage") as cursor:
            row = await cursor.fetchone()
            total_call_provider_cost = row[0] or 0.0
            total_call_customer_revenue = row[1] or 0.0
            total_call_duration_seconds = row[2] or 0.0
            
    total_minutes = total_call_duration_seconds / 60.0
    internal_ai_cost = total_minutes * 0.80 
    
    total_revenue = mrr + total_call_customer_revenue
    total_cogs = mrr_cogs + total_call_provider_cost + internal_ai_cost
    gross_profit = total_revenue - total_cogs
    gross_margin_pct = (gross_profit / total_revenue * 100.0) if total_revenue > 0 else 100.0
    
    return {
        "revenue": round(total_revenue, 2),
        "cogs": round(total_cogs, 2),
        "grossProfit": round(gross_profit, 2),
        "grossMarginPct": round(gross_margin_pct, 1),
        "mrr": round(mrr, 2),
        "telephonySpend": round(mrr_cogs + total_call_provider_cost, 2),
        "aiSpend": round(internal_ai_cost, 2)
    }

@app.get("/api/v1/billing/summary")
@app.get("/api/billing/summary")
async def get_customer_billing_summary(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    clerk_user_id, tenant_id = context
    
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        
        async with db.execute(
            "SELECT SUM(qeta_price_monthly) FROM phone_numbers WHERE organization_id = ? AND status = 'active'",
            (str(tenant_id),)
        ) as cursor:
            row = await cursor.fetchone()
            numbers_sub = row[0] or 0.0
            
        async with db.execute(
            "SELECT SUM(customer_charge), SUM(duration_seconds) FROM call_usage WHERE organization_id = ?",
            (str(tenant_id),)
        ) as cursor:
            row = await cursor.fetchone()
            call_usage_charge = row[0] or 0.0
            duration_sec = row[1] or 0.0
            
        async with db.execute(
            "SELECT phone_number, qeta_price_monthly, status FROM phone_numbers WHERE organization_id = ? AND status = 'active'",
            (str(tenant_id),)
        ) as cursor:
            rows = await cursor.fetchall()
            active_subs = [dict(r) for r in rows]
            
    total_minutes = duration_sec / 60.0
    ai_usage_charge = total_minutes * 1.50
    total_bill = 799.0 + numbers_sub + call_usage_charge + ai_usage_charge
    
    return {
        "plan": "Qeta Business",
        "planPrice": 799.0,
        "numbersSub": numbers_sub,
        "callUsage": round(call_usage_charge, 2),
        "aiUsage": round(ai_usage_charge, 2),
        "total": round(total_bill, 2),
        "activeSubscriptions": active_subs,
        "status": "Billing infrastructure ready"
    }
@app.on_event("startup")
async def start_campaign_scheduler():
    asyncio.create_task(campaign_scheduler_loop())


# ──────────────────────────────────────────────
# PHASE 3 — FOLLOW-UPS, NOTIFICATIONS & TIMELINE
# ──────────────────────────────────────────────
from backend.app.db.database import (
    get_follow_ups_for_tenant,
    get_follow_up_by_id,
    update_follow_up_status,
    reschedule_follow_up_record,
    cancel_follow_up_record,
    create_follow_up_record
)
from backend.app.services.notification_service import (
    get_notification_preferences,
    update_notification_preferences,
    create_notification
)

class RescheduleFollowUpRequest(BaseModel):
    scheduled_at: str
    timezone: Optional[str] = "UTC"

class CreateFollowUpRequest(BaseModel):
    contact_id: str
    agent_id: str
    campaign_id: Optional[str] = None
    scheduled_at: str
    timezone: Optional[str] = "UTC"
    reason: Optional[str] = None

class NotificationPreferencesUpdateRequest(BaseModel):
    email_notifications_enabled: Optional[bool] = None
    notify_on_new_lead: Optional[bool] = None
    notify_on_high_intent: Optional[bool] = None
    notify_on_appointment: Optional[bool] = None
    notify_on_callback: Optional[bool] = None
    notify_on_campaign_complete: Optional[bool] = None
    notify_on_low_balance: Optional[bool] = None
    notify_on_daily_summary: Optional[bool] = None
    notify_on_weekly_summary: Optional[bool] = None
    notify_on_followup: Optional[bool] = None
    owner_email: Optional[str] = None


# ── Follow-up Endpoints ──

@app.get("/api/v1/followups")
async def list_follow_ups(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    """List all follow-ups for the authenticated organization."""
    clerk_user_id, tenant_id = context
    try:
        follow_ups = await get_follow_ups_for_tenant(tenant_id)
        return {"success": True, "followUps": follow_ups}
    except Exception as e:
        logger.error(f"Error listing follow-ups for {tenant_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/v1/followups/{follow_up_id}")
async def get_follow_up(follow_up_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    """Get a single follow-up record. Returns 404 if it does not belong to the org."""
    clerk_user_id, tenant_id = context
    fw = await get_follow_up_by_id(follow_up_id, tenant_id)
    if not fw:
        raise HTTPException(status_code=404, detail="Follow-up not found.")
    return {"success": True, "followUp": fw}

@app.post("/api/v1/followups")
async def create_follow_up(req: CreateFollowUpRequest, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    """Manually create a follow-up for a contact."""
    clerk_user_id, tenant_id = context
    try:
        fw = await create_follow_up_record(
            contact_id=req.contact_id,
            organization_id=tenant_id,
            agent_id=req.agent_id,
            campaign_id=req.campaign_id,
            scheduled_at=req.scheduled_at,
            timezone=req.timezone,
            reason=req.reason,
            status="SCHEDULED",
            created_by=clerk_user_id,
            customer_requested=False
        )
        return {"success": True, "followUp": fw}
    except Exception as e:
        logger.error(f"Error creating follow-up for {tenant_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.patch("/api/v1/followups/{follow_up_id}/reschedule")
async def reschedule_follow_up(follow_up_id: str, req: RescheduleFollowUpRequest, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    """Reschedule a pending follow-up to a new date/time."""
    clerk_user_id, tenant_id = context
    fw = await get_follow_up_by_id(follow_up_id, tenant_id)
    if not fw:
        raise HTTPException(status_code=404, detail="Follow-up not found.")
    success = await reschedule_follow_up_record(follow_up_id, tenant_id, req.scheduled_at, req.timezone)
    return {"success": success}

@app.delete("/api/v1/followups/{follow_up_id}")
async def cancel_follow_up(follow_up_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    """Cancel a pending follow-up."""
    clerk_user_id, tenant_id = context
    fw = await get_follow_up_by_id(follow_up_id, tenant_id)
    if not fw:
        raise HTTPException(status_code=404, detail="Follow-up not found.")
    success = await cancel_follow_up_record(follow_up_id, tenant_id)
    return {"success": success}


# ── Notifications Endpoints ──

@app.get("/api/v1/notifications")
async def list_notifications(
    is_read: Optional[bool] = Query(None),
    limit: int = Query(50, le=200),
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    """List in-app notifications for the authenticated organization."""
    clerk_user_id, tenant_id = context
    import aiosqlite
    from backend.app.db.database import DB_PATH
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        query = "SELECT * FROM notifications WHERE organization_id = ?"
        params = [str(tenant_id)]
        if is_read is not None:
            query += " AND is_read = ?"
            params.append(1 if is_read else 0)
        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        async with db.execute(query, params) as cursor:
            rows = [dict(r) for r in await cursor.fetchall()]
    return {"success": True, "notifications": rows}

@app.patch("/api/v1/notifications/{notification_id}/read")
async def mark_notification_read(notification_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    """Mark a specific notification as read."""
    clerk_user_id, tenant_id = context
    import aiosqlite
    from backend.app.db.database import DB_PATH
    async with aiosqlite.connect(DB_PATH) as db:
        res = await db.execute(
            "UPDATE notifications SET is_read = 1, read_at = CURRENT_TIMESTAMP WHERE id = ? AND organization_id = ?",
            (notification_id, str(tenant_id))
        )
        await db.commit()
        if res.rowcount == 0:
            raise HTTPException(status_code=404, detail="Notification not found.")
    return {"success": True}

@app.patch("/api/v1/notifications/read-all")
async def mark_all_notifications_read(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    """Mark all unread notifications as read for the organization."""
    clerk_user_id, tenant_id = context
    import aiosqlite
    from backend.app.db.database import DB_PATH
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE notifications SET is_read = 1, read_at = CURRENT_TIMESTAMP WHERE organization_id = ? AND is_read = 0",
            (str(tenant_id),)
        )
        await db.commit()
    return {"success": True}

@app.get("/api/v1/notifications/preferences")
async def get_notif_preferences(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    """Get organization's notification preferences."""
    clerk_user_id, tenant_id = context
    prefs = await get_notification_preferences(tenant_id)
    return {"success": True, "preferences": prefs}

@app.patch("/api/v1/notifications/preferences")
async def update_notif_preferences(req: NotificationPreferencesUpdateRequest, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    """Update the organization's notification preferences."""
    clerk_user_id, tenant_id = context
    updates = {k: (1 if v else 0) if isinstance(v, bool) else v for k, v in req.model_dump(exclude_none=True).items()}
    prefs = await update_notification_preferences(tenant_id, updates)
    return {"success": True, "preferences": prefs}


# ── Customer Timeline Endpoints ──

@app.get("/api/v1/crm/profiles/{profile_id}/timeline")
async def get_contact_timeline(profile_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    """Get the full CRM timeline for a contact."""
    clerk_user_id, tenant_id = context
    import aiosqlite
    from backend.app.db.database import DB_PATH
    # Verify contact belongs to tenant
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT id FROM crm_profiles WHERE id = ? AND organization_id = ?", (profile_id, str(tenant_id))) as cursor:
            if not await cursor.fetchone():
                raise HTTPException(status_code=404, detail="Contact not found.")
        async with db.execute(
            "SELECT * FROM customer_timeline_events WHERE contact_id = ? AND organization_id = ? ORDER BY created_at DESC",
            (profile_id, str(tenant_id))
        ) as cursor:
            events = [dict(r) for r in await cursor.fetchall()]
    return {"success": True, "timeline": events}

@app.get("/api/v1/crm/profiles/{profile_id}/followups")
async def get_contact_follow_ups(profile_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    """Get all scheduled follow-ups for a specific CRM contact."""
    clerk_user_id, tenant_id = context
    import aiosqlite
    from backend.app.db.database import DB_PATH
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT id FROM crm_profiles WHERE id = ? AND organization_id = ?", (profile_id, str(tenant_id))) as cursor:
            if not await cursor.fetchone():
                raise HTTPException(status_code=404, detail="Contact not found.")
        async with db.execute(
            "SELECT * FROM follow_ups WHERE contact_id = ? AND organization_id = ? ORDER BY scheduled_at ASC",
            (profile_id, str(tenant_id))
        ) as cursor:
            follow_ups = [dict(r) for r in await cursor.fetchall()]
    return {"success": True, "followUps": follow_ups}

@app.patch("/api/v1/crm/profiles/{profile_id}/dnc")
async def toggle_contact_dnc(profile_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    """Toggle Do-Not-Contact status on a CRM profile."""
    clerk_user_id, tenant_id = context
    import aiosqlite
    from backend.app.db.database import DB_PATH, update_crm_dnc_status
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT phone_number, do_not_contact FROM crm_profiles WHERE id = ? AND organization_id = ?", (profile_id, str(tenant_id))) as cursor:
            row = await cursor.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Contact not found.")
            phone = row["phone_number"]
            current_dnc = row["do_not_contact"]
    new_dnc = not bool(current_dnc)
    await update_crm_dnc_status(tenant_id, phone, new_dnc)
    return {"success": True, "do_not_contact": new_dnc}


# ═══════════════════════════════════════════════════════
# PHASE 3 — eKYC + WALLET/LEDGER + BILLING + NUMBER PURCHASE
# ═══════════════════════════════════════════════════════
from backend.app.services.kyc_service import (
    get_kyc_status as svc_get_kyc_status,
    start_kyc as svc_start_kyc,
    submit_kyc_document as svc_submit_kyc_document,
    admin_approve_kyc as svc_approve_kyc,
    admin_reject_kyc as svc_reject_kyc,
    get_required_documents as svc_get_doc_types,
    start_hosted_kyc_session as svc_start_hosted_kyc_session,
    is_kyc_verified as svc_is_kyc_verified,
    get_all_kyc_records_admin as svc_all_kyc_admin,
    KYC_VERIFIED
)
from backend.app.services.wallet_service import (
    get_balance as svc_get_balance,
    credit as svc_credit,
    debit as svc_debit,
    get_ledger as svc_get_ledger,
    get_usage_summary as svc_get_usage_summary,
    configure_auto_recharge as svc_configure_auto_recharge,
    charge_voice_usage as svc_charge_voice_usage,
    InsufficientFundsError,
    TYPE_CREDIT_PURCHASE, TYPE_PHONE_NUMBER, TYPE_REFUND, TYPE_PROVISIONING_REFUND
)


# ── eKYC Pydantic models ──
class KYCStartRequest(BaseModel):
    business_name: str
    business_type: str
    country: str

class KYCStartSessionRequest(BaseModel):
    business_name: str
    business_type: str
    country: str
    email: str
    redirect_url: str

class KYCSubmitRequest(BaseModel):
    document_type: str
    document_number: str
    country: str
    business_name: str
    business_type: str

class KYCAdminRejectRequest(BaseModel):
    rejection_reason: str
    reviewer_notes: Optional[str] = None

class KYCAdminApproveRequest(BaseModel):
    reviewer_notes: Optional[str] = None

# ── Wallet/Billing Pydantic models ──
class AddCreditsRequest(BaseModel):
    amount: float
    description: Optional[str] = "Credits added by customer"
    idempotency_key: Optional[str] = None

class AutoRechargeRequest(BaseModel):
    enabled: bool
    threshold: Optional[float] = 300.0
    recharge_amount: Optional[float] = 1000.0

# ── Number Purchase Pydantic models ──
class NumberPurchaseRequest(BaseModel):
    phone_number: str
    country: str
    number_type: str = "local"
    area_code: Optional[str] = None
    friendly_name: Optional[str] = None
    agent_id: Optional[str] = None
    idempotency_key: Optional[str] = None


# ═══════════════════════
# eKYC ENDPOINTS
# ═══════════════════════

@app.get("/api/v1/kyc")
async def get_org_kyc_status(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    """Get the eKYC verification status for the authenticated organization."""
    clerk_user_id, tenant_id = context
    kyc = await svc_get_kyc_status(tenant_id)
    return {"success": True, "kyc": kyc}

@app.get("/api/v1/kyc/document-types")
async def get_kyc_document_types(country: str = "IN", context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    """Return the acceptable KYC document types for the given country (configurable, not hardcoded)."""
    clerk_user_id, tenant_id = context
    doc_types = svc_get_doc_types(country)
    return {"success": True, "country": country.upper(), "document_types": doc_types}

@app.post("/api/v1/kyc/start")
async def start_org_kyc(req: KYCStartRequest, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    """Start the eKYC process for the organization."""
    clerk_user_id, tenant_id = context
    kyc = await svc_start_kyc(tenant_id, req.business_name, req.business_type, req.country)
    return {"success": True, "kyc": kyc}

@app.post("/api/v1/kyc/start-session")
async def start_org_kyc_session(
    req: KYCStartSessionRequest,
    request: Request,
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    """Start a real Vobiz-hosted KYC session and get redirect widget_url."""
    clerk_user_id, tenant_id = context
    
    # Resolve QETA base webhook URL dynamically from incoming request
    base_url = str(request.base_url).rstrip('/')
    webhook_url = f"{base_url}/api/v1/telephony/webhooks/kyc"
    
    logger.info(f"Starting hosted KYC session. webhook_url={webhook_url}")
    session_data = await svc_start_hosted_kyc_session(
        organization_id=tenant_id,
        business_name=req.business_name,
        business_type=req.business_type,
        country=req.country,
        email=req.email,
        redirect_url=req.redirect_url,
        webhook_url=webhook_url
    )
    return session_data

@app.post("/api/v1/telephony/webhooks/kyc")
async def vobiz_kyc_webhook(request: Request):
    """
    Idempotent Vobiz webhook receiver for sub-account KYC status updates.
    Validates signature if configured, updates local database.
    """
    try:
        body_bytes = await request.body()
        data = await request.json()
        logger.info(f"Received Vobiz KYC webhook: {data}")
        
        session_id = data.get("session_id")
        sub_auth_id = data.get("account_auth_id")
        status = data.get("status", "").lower() # verified, failed, pending
        
        if not session_id or not sub_auth_id:
            raise HTTPException(status_code=400, detail="Missing required session_id or account_auth_id in payload.")

        # HMAC Signature Validation if Vobiz Token is configured
        vobiz_secret = os.getenv("VOBIZ_X_AUTH_TOKEN") or os.getenv("VOBIZ_PASSWORD")
        received_sig = request.headers.get("X-Vobiz-Signature-V3")
        if received_sig and vobiz_secret:
            import hmac, hashlib
            computed = hmac.new(
                vobiz_secret.encode("utf-8"),
                body_bytes,
                hashlib.sha256
            ).hexdigest()
            if not hmac.compare_digest(computed, received_sig):
                logger.warning("Vobiz webhook signature validation failed! Rejecting request.")
                raise HTTPException(status_code=401, detail="Invalid signature")

        # Resolve organization by sub_auth_id or session_id
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT organization_id FROM org_kyc WHERE vobiz_sub_account_id = ? OR kyc_reference_id = ?",
                (sub_auth_id, session_id)
            ) as cursor:
                row = await cursor.fetchone()
                
            if not row:
                logger.warning(f"Vobiz sub-account {sub_auth_id} / session {session_id} not mapped to any organization.")
                return {"success": False, "message": "Unknown organization context"}
            
            organization_id = row["organization_id"]
            
            # Map Vobiz status to QETA internal status machine
            now = datetime.utcnow().isoformat()
            if status == "verified":
                internal_status = "VERIFIED"
                await db.execute(
                    """UPDATE org_kyc 
                       SET status = ?, verified_at = ?, rejection_reason = NULL, updated_at = ?
                       WHERE organization_id = ?""",
                    (internal_status, now, now, organization_id)
                )
                await db.execute(
                    "UPDATE organizations SET kyc_status = ? WHERE id = ?",
                    (internal_status, organization_id)
                )
            elif status == "failed":
                internal_status = "REJECTED"
                rejection_msg = data.get("message", "Verification failed on Vobiz widget.")
                await db.execute(
                    """UPDATE org_kyc 
                       SET status = ?, rejection_reason = ?, verified_at = NULL, updated_at = ?
                       WHERE organization_id = ?""",
                    (internal_status, rejection_msg, now, organization_id)
                )
                await db.execute(
                    "UPDATE organizations SET kyc_status = ? WHERE id = ?",
                    (internal_status, organization_id)
                )
            else:
                # Keep it in SUBMITTED / pending review
                logger.info(f"Vobiz KYC status is {status}, keeping internal state as is.")

            await db.commit()
            
        logger.info(f"Idempotent webhook processed for org {organization_id}. status={status}")
        return {"success": True, "message": "Webhook processed successfully"}
        
    except Exception as e:
        logger.error(f"Error in vobiz_kyc_webhook: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/kyc/submit")
async def submit_org_kyc(
    document_type: str = Form(...),
    document_number: str = Form(...),
    country: str = Form(...),
    business_name: str = Form(...),
    business_type: str = Form(...),
    file: UploadFile = File(...),
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    """
    Submit eKYC documents for organization verification.
    Document is stored server-side — never returned to customer or cross-tenant.
    """
    clerk_user_id, tenant_id = context
    
    # Validate document type is acceptable for country
    valid_types = [d["id"] for d in svc_get_doc_types(country)]
    if document_type not in valid_types:
        raise HTTPException(
            status_code=400,
            detail=f"Document type '{document_type}' is not accepted for {country}. Accepted: {valid_types}"
        )
    
    # Store document server-side in org-isolated path
    kyc_dir = os.path.join("kyc_documents", str(tenant_id))
    os.makedirs(kyc_dir, exist_ok=True)
    file_ext = os.path.splitext(getattr(file, 'filename', 'document.pdf'))[1] or '.pdf'
    file_path = os.path.join(kyc_dir, f"{uuid.uuid4().hex[:8]}_{document_type}{file_ext}")
    
    content = await file.read()
    with open(file_path, "wb") as f:
        f.write(content)
    
    kyc = await svc_submit_kyc_document(
        organization_id=tenant_id,
        document_type=document_type,
        document_number=document_number,
        document_path=file_path,
        country=country,
        business_name=business_name,
        business_type=business_type
    )
    return {"success": True, "kyc": kyc}

@app.post("/api/v1/admin/kyc/{org_id}/approve")
async def admin_approve_kyc_endpoint(
    org_id: str,
    req: KYCAdminApproveRequest,
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    """Admin-only: Approve org KYC. Never accessible to customer-facing UI."""
    clerk_user_id, tenant_id = context
    role = await get_user_organization_role(clerk_user_id, tenant_id)
    if role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Admin access required.")
    kyc = await svc_approve_kyc(org_id, req.reviewer_notes)
    return {"success": True, "kyc": kyc}

@app.post("/api/v1/admin/kyc/{org_id}/reject")
async def admin_reject_kyc_endpoint(
    org_id: str,
    req: KYCAdminRejectRequest,
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    """Admin-only: Reject org KYC with reason. Never accessible to customer-facing UI."""
    clerk_user_id, tenant_id = context
    role = await get_user_organization_role(clerk_user_id, tenant_id)
    if role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Admin access required.")
    kyc = await svc_reject_kyc(org_id, req.rejection_reason, req.reviewer_notes)
    return {"success": True, "kyc": kyc}

@app.get("/api/v1/admin/kyc")
async def admin_list_all_kyc(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    """Admin-only: List all org KYC records. Never exposed to customer UI."""
    clerk_user_id, tenant_id = context
    role = await get_user_organization_role(clerk_user_id, tenant_id)
    if role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Admin access required.")
    records = await svc_all_kyc_admin()
    return {"success": True, "kyc_records": records}


# ═══════════════════════
# WALLET & BILLING ENDPOINTS
# ═══════════════════════

@app.get("/api/v1/billing/balance")
async def get_billing_balance(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    """Get the current wallet balance. Provider cost is NEVER returned here."""
    clerk_user_id, tenant_id = context
    balance = await svc_get_balance(tenant_id)
    return {"success": True, **balance}

@app.post("/api/v1/billing/credits/add")
async def add_credits(req: AddCreditsRequest, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    """
    Add credits to the org wallet.
    In production, this would be gated by a payment gateway webhook.
    For now, manually adds credits (e.g., after Razorpay confirmation).
    """
    clerk_user_id, tenant_id = context
    if req.amount <= 0 or req.amount > 100000:
        raise HTTPException(status_code=400, detail="Credit amount must be between ₹1 and ₹1,00,000.")
    
    idempotency_key = req.idempotency_key or f"manual_credit_{tenant_id}_{uuid.uuid4().hex[:8]}"
    entry = await svc_credit(
        organization_id=tenant_id,
        amount=req.amount,
        ledger_type=TYPE_CREDIT_PURCHASE,
        description=req.description or "Credits added",
        idempotency_key=idempotency_key,
        source="customer"
    )
    balance = await svc_get_balance(tenant_id)
    return {"success": True, "entry": entry, "new_balance": balance["balance"]}

@app.get("/api/v1/billing/ledger")
async def get_billing_ledger(
    limit: int = Query(50, le=200),
    offset: int = Query(0),
    type: Optional[str] = Query(None),
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    """Get the immutable transaction ledger for this organization. Provider cost never included."""
    clerk_user_id, tenant_id = context
    entries = await svc_get_ledger(tenant_id, limit=limit, offset=offset, ledger_type=type)
    return {"success": True, "ledger": entries, "count": len(entries)}

@app.get("/api/v1/billing/usage")
async def get_billing_usage_summary(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    """Get usage summary (calls, AI, numbers). Provider cost is never returned."""
    clerk_user_id, tenant_id = context
    usage = await svc_get_usage_summary(tenant_id)
    return {"success": True, "usage": usage}

@app.patch("/api/v1/billing/auto-recharge")
async def set_auto_recharge(req: AutoRechargeRequest, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    """Configure auto-recharge settings for the org wallet."""
    clerk_user_id, tenant_id = context
    if req.threshold < 0 or req.recharge_amount <= 0:
        raise HTTPException(status_code=400, detail="Invalid auto-recharge configuration.")
    balance = await svc_configure_auto_recharge(
        organization_id=tenant_id,
        enabled=req.enabled,
        threshold=req.threshold,
        recharge_amount=req.recharge_amount
    )
    return {"success": True, **balance}

@app.get("/api/v1/billing/dashboard")
async def get_billing_dashboard(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    """
    Combined billing dashboard data.
    NEVER returns provider_cost or provider_monthly_cost.
    """
    clerk_user_id, tenant_id = context
    
    balance = await svc_get_balance(tenant_id)
    usage = await svc_get_usage_summary(tenant_id)
    recent_ledger = await svc_get_ledger(tenant_id, limit=10)
    
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT id, phone_number, friendly_name, status, provisioning_status,
                      qeta_price_monthly, currency, next_billing_at, assigned_agent_id, payment_status
               FROM phone_numbers 
               WHERE organization_id = ? AND status != 'released'
               ORDER BY created_at DESC""",
            (str(tenant_id),)
        ) as cursor:
            numbers = [dict(r) for r in await cursor.fetchall()]
            # Strip provider_cost_monthly from customer response
            for n in numbers:
                n.pop("provider_cost_monthly", None)
    
    kyc = await svc_get_kyc_status(tenant_id)
    
    return {
        "success": True,
        "balance": balance,
        "usage": usage,
        "recent_transactions": recent_ledger,
        "phone_numbers": numbers,
        "kyc_status": kyc.get("status", "NOT_STARTED"),
        "plan": "Qeta Business",
        "plan_price": 799.0,
        "currency": "INR"
    }

@app.get("/api/v1/billing/phone-numbers")
async def get_billing_phone_numbers(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    """Get phone number billing details for the org. Provider cost excluded."""
    clerk_user_id, tenant_id = context
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT id, phone_number, friendly_name, status, provisioning_status,
                      payment_status, qeta_price_monthly, currency, next_billing_at,
                      purchased_at, assigned_agent_id
               FROM phone_numbers WHERE organization_id = ? AND status != 'released'""",
            (str(tenant_id),)
        ) as cursor:
            numbers = [dict(r) for r in await cursor.fetchall()]
    return {"success": True, "phone_numbers": numbers}


# ═══════════════════════
# NUMBER PURCHASE FLOW
# ═══════════════════════

@app.post("/api/v1/phone-numbers/purchase")
async def purchase_phone_number(
    req: NumberPurchaseRequest,
    context: Tuple[str, str] = Depends(get_current_user_and_tenant)
):
    """
    Full number purchase flow:
    PAYMENT_PENDING → check KYC → debit wallet → PAYMENT_CONFIRMED
    → provision via Vobiz → PROVISIONING → ACTIVE
    On provisioning failure: PROVISIONING_FAILED → auto-refund ledger entry.
    Provider cost is NEVER returned to customer.
    """
    clerk_user_id, tenant_id = context
    
    # 1. Role check
    role = await get_user_organization_role(clerk_user_id, tenant_id)
    if role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Only organization owners or admins can purchase phone numbers.")
    
    # 2. KYC gate: India requires VERIFIED KYC
    if req.country.upper() == "IN":
        kyc_verified = await svc_is_kyc_verified(tenant_id)
        if not kyc_verified:
            raise HTTPException(
                status_code=403,
                detail="Business verification (eKYC) is required before purchasing an Indian phone number. Please complete verification first."
            )
    
    # 3. Idempotency — prevent duplicate purchases
    idempotency_key = req.idempotency_key or f"purch_{tenant_id}_{req.phone_number}"
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM number_transactions WHERE idempotency_key = ?",
            (idempotency_key,)
        ) as cursor:
            existing_txn = await cursor.fetchone()
            if existing_txn:
                existing_txn = dict(existing_txn)
                if existing_txn["payment_status"] in ("PAYMENT_CONFIRMED", "ACTIVE"):
                    # Return existing active number
                    async with db.execute(
                        "SELECT * FROM phone_numbers WHERE number_transaction_id = ? AND organization_id = ?",
                        (existing_txn["id"], str(tenant_id))
                    ) as nc:
                        nr = await nc.fetchone()
                    return {"success": True, "idempotent": True, "number": dict(nr) if nr else {}, "transaction": existing_txn}
    
    # 4. Get pricing
    provider_name = os.getenv("TELEPHONY_PROVIDER", "vobiz").lower()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT qeta_price_monthly, setup_cost, currency FROM phone_number_pricing WHERE provider = ? AND country = ? AND number_type = ? AND active = 1",
            (provider_name, req.country.upper(), req.number_type)
        ) as cursor:
            pricing = await cursor.fetchone()
    
    if not pricing:
        raise HTTPException(status_code=422, detail=f"No pricing configured for {req.country.upper()} {req.number_type} numbers. Contact support.")
    
    monthly_price = pricing["qeta_price_monthly"]
    setup_cost = pricing["setup_cost"] or 0.0
    total_charge = monthly_price + setup_cost
    currency = pricing["currency"]
    
    # 5. Check wallet balance
    balance_info = await svc_get_balance(tenant_id)
    if balance_info["balance"] < total_charge:
        raise HTTPException(
            status_code=402,
            detail=f"Insufficient wallet balance. Required: ₹{total_charge:.2f}, Available: ₹{balance_info['balance']:.2f}. Please add credits first."
        )
    
    # 6. Create transaction record (PAYMENT_PENDING)
    txn_id = f"txn_{uuid.uuid4().hex[:12]}"
    now = datetime.utcnow().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO number_transactions 
               (id, organization_id, phone_number, amount, currency, payment_status, provisioning_status, provider, idempotency_key)
               VALUES (?, ?, ?, ?, ?, 'PAYMENT_PENDING', 'NOT_STARTED', ?, ?)""",
            (txn_id, str(tenant_id), req.phone_number, total_charge, currency, provider_name, idempotency_key)
        )
        await db.commit()
    
    # 7. Debit wallet (PAYMENT_CONFIRMED)
    try:
        ledger_entry = await svc_debit(
            organization_id=tenant_id,
            amount=total_charge,
            ledger_type=TYPE_PHONE_NUMBER,
            description=f"Phone number purchase: {req.phone_number}",
            reference_id=txn_id,
            reference_type="number_transaction",
            idempotency_key=f"debit_{idempotency_key}",
            source="number_purchase"
        )
    except InsufficientFundsError as e:
        raise HTTPException(status_code=402, detail=str(e))
    
    # Update transaction to PAYMENT_CONFIRMED
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE number_transactions SET payment_status = 'PAYMENT_CONFIRMED', ledger_entry_id = ?, updated_at = ? WHERE id = ?",
            (ledger_entry["id"], now, txn_id)
        )
        await db.commit()
    
    # 8. Provision via Vobiz (PROVISIONING)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE number_transactions SET provisioning_status = 'PROVISIONING', updated_at = ? WHERE id = ?",
            (now, txn_id)
        )
        await db.commit()
    
    try:
        provider_inst = await get_telephony_provider(str(tenant_id))

        purchase_info = await provider_inst.provision_number(
            phone_number=req.phone_number,
            country=req.country,
            organization_id=str(tenant_id)
        )
        
        # Configure inbound webhook
        base_url = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")
        webhook_url = f"{base_url}/api/v1/telephony/webhooks/incoming"
        await provider_inst.configure_webhook(
            provider_number_id=purchase_info["provider_number_id"],
            webhook_url=webhook_url
        )
        
    except TelephonyConfigurationError as e:
        # Telephony not configured — refund immediately
        await _refund_failed_number_purchase(tenant_id, txn_id, req.phone_number, total_charge, str(e))
        return JSONResponse(status_code=503, content={
            "success": False,
            "error": "TELEPHONY_NOT_CONFIGURED",
            "message": "Phone numbers are temporarily unavailable. Your payment has been refunded to your wallet."
        })
    except Exception as e:
        # Provider failure — refund and mark PROVISIONING_FAILED
        await _refund_failed_number_purchase(tenant_id, txn_id, req.phone_number, total_charge, str(e))
        return JSONResponse(status_code=503, content={
            "success": False,
            "error": "PROVISIONING_FAILED",
            "message": f"Number provisioning failed. Your ₹{total_charge:.2f} has been refunded to your Qeta wallet. Our team will investigate."
        })
    
    # 9. Save number record (ACTIVE)
    # India: starts as PROVISIONING (awaiting KYC approval at number level), others: ACTIVE
    prov_status = "PROVISIONING" if req.country.upper() == "IN" else "ACTIVE"
    from datetime import timedelta
    next_billing = (datetime.utcnow() + timedelta(days=30)).isoformat()
    
    number_id = f"num_{uuid.uuid4().hex[:10]}"
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO phone_numbers
               (id, organization_id, phone_number, friendly_name, provider, provider_number_id,
                country, area_code, number_type,
                voice_enabled, sms_enabled, inbound_enabled, outbound_enabled,
                status, provisioning_status, payment_status,
                qeta_price_monthly, setup_cost, currency,
                next_billing_at, purchased_at, number_transaction_id, kyc_status, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 1, 1, 1, 'active', ?, 'PAYMENT_CONFIRMED',
                       ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)""",
            (
                number_id, str(tenant_id), purchase_info["phone_number"],
                req.friendly_name or f"Qeta {purchase_info['phone_number']}",
                purchase_info["provider"], purchase_info["provider_number_id"],
                req.country.upper(), req.area_code or "", req.number_type,
                prov_status, monthly_price, setup_cost, currency,
                next_billing, now, txn_id,
                "APPROVED" if req.country.upper() != "IN" else "PENDING"
            )
        )
        await db.execute(
            "UPDATE number_transactions SET provisioning_status = 'ACTIVE', provider_number_id = ?, updated_at = ? WHERE id = ?",
            (purchase_info["provider_number_id"], now, txn_id)
        )
        await db.commit()
    
    # 10. Assign to agent if requested
    if req.agent_id and prov_status == "ACTIVE":
        await assign_phone_number_to_agent(number_id, tenant_id, req.agent_id)
    
    # 11. Return number info (never include provider_cost_monthly)
    return {
        "success": True,
        "number": {
            "id": number_id,
            "phone_number": purchase_info["phone_number"],
            "status": "active",
            "provisioning_status": prov_status,
            "payment_status": "PAYMENT_CONFIRMED",
            "qeta_price_monthly": monthly_price,
            "currency": currency,
            "next_billing_at": next_billing,
            "country": req.country.upper(),
            "number_type": req.number_type,
            "kyc_status": "APPROVED" if req.country.upper() != "IN" else "PENDING",
        },
        "transaction_id": txn_id,
        "message": "Your Qeta number has been provisioned successfully." if prov_status == "ACTIVE" else "Number provisioned. Please complete number-level KYC to activate calls."
    }


async def _refund_failed_number_purchase(org_id: str, txn_id: str, phone_number: str, amount: float, error: str):
    """Internal helper: refund a failed number purchase to the org wallet."""
    try:
        await svc_credit(
            organization_id=org_id,
            amount=amount,
            ledger_type=TYPE_PROVISIONING_REFUND,
            description=f"Auto-refund: {phone_number} provisioning failed",
            reference_id=txn_id,
            reference_type="number_transaction",
            idempotency_key=f"refund_{txn_id}",
            source="system_refund"
        )
    except Exception as refund_err:
        logger.error(f"CRITICAL: Refund failed for txn={txn_id} org={org_id}: {refund_err}")
    
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE number_transactions SET payment_status = 'REFUNDED', provisioning_status = 'PROVISIONING_FAILED', error_message = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (error[:500], txn_id)
        )
        await db.commit()


@app.get("/api/v1/phone-numbers/{number_id}/status")
async def get_number_provisioning_status(number_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    """Poll provisioning status for a purchased number. Org-isolated."""
    clerk_user_id, tenant_id = context
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT id, phone_number, status, provisioning_status, payment_status,
                      kyc_status, assigned_agent_id, qeta_price_monthly, currency, next_billing_at
               FROM phone_numbers WHERE id = ? AND organization_id = ?""",
            (number_id, str(tenant_id))
        ) as cursor:
            row = await cursor.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Phone number not found.")
    return {"success": True, "number": dict(row)}


@app.post("/api/v1/phone-numbers/{number_id}/retry-provision")
async def retry_number_provisioning(number_id: str, context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    """Retry provisioning for a PROVISIONING_FAILED number. Org-isolated."""
    clerk_user_id, tenant_id = context
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM phone_numbers WHERE id = ? AND organization_id = ?",
            (number_id, str(tenant_id))
        ) as cursor:
            row = await cursor.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Phone number not found.")
            nr = dict(row)
    
    if nr.get("provisioning_status") != "PROVISIONING_FAILED":
        raise HTTPException(status_code=400, detail="Number is not in PROVISIONING_FAILED state.")
    
    try:
        provider_inst = await get_telephony_provider(str(tenant_id))

        purchase_info = await provider_inst.provision_number(
            phone_number=nr["phone_number"],
            country=nr.get("country", "IN"),
            organization_id=str(tenant_id)
        )
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                "UPDATE phone_numbers SET provisioning_status = 'ACTIVE', provider_number_id = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (purchase_info["provider_number_id"], number_id)
            )
            await db.commit()
        return {"success": True, "message": "Number provisioned successfully.", "provisioning_status": "ACTIVE"}
    except Exception as e:
        return {"success": False, "message": f"Retry failed: {e}", "provisioning_status": "PROVISIONING_FAILED"}


# ═══════════════════════
# ADMIN BILLING (never exposed to customer)
# ═══════════════════════

@app.get("/api/v1/admin/billing/summary")
async def admin_billing_summary(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    """
    Admin-only: Revenue, provider cost, gross margin.
    This endpoint is NEVER rendered in the customer billing UI.
    """
    clerk_user_id, tenant_id = context
    role = await get_user_organization_role(clerk_user_id, tenant_id)
    if role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Admin access required.")
    
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        
        # Revenue = sum of customer charges
        async with db.execute(
            "SELECT COALESCE(SUM(customer_charge), 0) FROM call_usage WHERE organization_id = ?",
            (str(tenant_id),)
        ) as cursor:
            voice_revenue = (await cursor.fetchone())[0]
        
        # Provider cost = internal only
        async with db.execute(
            "SELECT COALESCE(SUM(provider_cost), 0) FROM call_usage WHERE organization_id = ?",
            (str(tenant_id),)
        ) as cursor:
            provider_cost = (await cursor.fetchone())[0]
        
        # Number revenue (qeta_price) vs provider cost
        async with db.execute(
            """SELECT COALESCE(SUM(qeta_price_monthly), 0) as qeta_rev, 
                      COALESCE(SUM(provider_cost_monthly), 0) as prov_cost,
                      COUNT(*) as number_count
               FROM phone_numbers WHERE organization_id = ? AND status = 'active'""",
            (str(tenant_id),)
        ) as cursor:
            num_row = await cursor.fetchone()
        
    number_revenue = num_row["qeta_rev"]
    number_provider_cost = num_row["prov_cost"]
    total_revenue = voice_revenue + number_revenue
    total_provider_cost = provider_cost + number_provider_cost
    
    return {
        "voice_revenue": round(voice_revenue, 2),
        "number_revenue": round(number_revenue, 2),
        "total_revenue": round(total_revenue, 2),
        "voice_provider_cost": round(provider_cost, 2),
        "number_provider_cost": round(number_provider_cost, 2),
        "total_provider_cost": round(total_provider_cost, 2),
        "gross_margin": round(total_revenue - total_provider_cost, 2),
        "margin_pct": round(((total_revenue - total_provider_cost) / total_revenue * 100) if total_revenue > 0 else 0, 1),
        "active_numbers": num_row["number_count"],
        "provider": os.getenv("TELEPHONY_PROVIDER", "vobiz"),
        "currency": "INR"
    }

@app.get("/api/v1/admin/numbers")
async def admin_list_all_numbers(context: Tuple[str, str] = Depends(get_current_user_and_tenant)):
    """Admin-only: All numbers across all orgs (includes provider cost)."""
    clerk_user_id, tenant_id = context
    role = await get_user_organization_role(clerk_user_id, tenant_id)
    if role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Admin access required.")
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM phone_numbers ORDER BY created_at DESC") as cursor:
            numbers = [dict(r) for r in await cursor.fetchall()]
    return {"success": True, "numbers": numbers}






