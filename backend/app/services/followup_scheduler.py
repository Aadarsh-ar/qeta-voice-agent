import os
import asyncio
import logging
import random
import json
from datetime import datetime, timedelta
import aiosqlite
from livekit import api

from backend.app.db.database import (
    DB_PATH,
    get_due_follow_ups,
    update_follow_up_status,
    check_dnc_status,
    create_call
)
from backend.app.services.notification_service import send_queued_emails
from backend.app.services.telephony_provider import get_telephony_provider

logger = logging.getLogger("followup_scheduler")

async def dispatch_follow_up_call(follow_up: dict):
    """Securely dispatch a follow-up outbound call using LiveKit and Telephony provider."""
    follow_up_id = follow_up["id"]
    contact_id = follow_up["contact_id"]
    tenant_id = follow_up["organization_id"]
    agent_id = follow_up["agent_id"]
    campaign_id = follow_up.get("campaign_id")
    attempt_num = follow_up.get("attempt_number", 1)

    # 1. Fetch Contact Details to get phone number
    phone_number = None
    contact_name = "Valued Customer"
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT phone_number, full_name FROM crm_profiles WHERE id = ? AND organization_id = ?",
            (str(contact_id), str(tenant_id))
        ) as cursor:
            row = await cursor.fetchone()
            if row:
                phone_number = row["phone_number"]
                contact_name = row["full_name"] or contact_name

    if not phone_number:
        logger.error(f"Cannot dispatch follow-up {follow_up_id}: contact {contact_id} has no phone number.")
        await update_follow_up_status(follow_up_id, tenant_id, "FAILED")
        return

    # 2. Check DNC suppression
    is_dnc = await check_dnc_status(tenant_id, phone_number)
    if is_dnc:
        logger.info(f"Follow-up {follow_up_id} cancelled because phone {phone_number} is on DNC list.")
        await update_follow_up_status(follow_up_id, tenant_id, "DO_NOT_CONTACT")
        return

    # 3. Mark in-progress
    await update_follow_up_status(follow_up_id, tenant_id, "IN_PROGRESS")

    # 4. Initiate Call Dispatch
    url = os.getenv("LIVEKIT_URL")
    api_key = os.getenv("LIVEKIT_API_KEY")
    api_secret = os.getenv("LIVEKIT_API_SECRET")

    if not (url and api_key and api_secret):
        logger.error("LiveKit credentials missing. Cannot dispatch follow-up call.")
        await update_follow_up_status(follow_up_id, tenant_id, "FAILED")
        return

    room_name = f"call-{phone_number.replace('+', '')}-{random.randint(1000, 9999)}"
    
    # Create call record
    await create_call(
        room_name=room_name,
        phone_number=phone_number,
        voice="aura-asteria-en", # Default fallback, agent worker resolves real voice
        model="groq",
        tenant_id=tenant_id,
        agent_id=agent_id,
        is_test_call=0
    )
    
    # Update call record with identifiers
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE calls SET contact_id = ?, campaign_id = ? WHERE room_name = ? AND organization_id = ?",
            (str(contact_id), str(campaign_id) if campaign_id else None, room_name, str(tenant_id))
        )
        await db.commit()

    try:
        dispatch_metadata = json.dumps({
            "phone_number": phone_number,
            "organization_id": tenant_id,
            "agent_id": agent_id,
            "campaign_id": campaign_id,
            "contact_id": contact_id,
            "call_id": room_name,
            "follow_up_id": follow_up_id
        })
        
        lk_api = api.LiveKitAPI(url=url, api_key=api_key, api_secret=api_secret)
        dispatch_req = api.CreateAgentDispatchRequest(
            agent_name="outbound-caller",
            room=room_name,
            metadata=dispatch_metadata
        )
        await lk_api.agent_dispatch.create_dispatch(dispatch_req)
        await lk_api.aclose()
        
        # Dial out via carrier
        outbound_number = os.getenv("VOBIZ_OUTBOUND_NUMBER") or "+911171366938"
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT phone_number FROM phone_numbers WHERE organization_id = ? AND status = 'active' LIMIT 1",
                (str(tenant_id),)
            ) as cursor:
                row = await cursor.fetchone()
                if row:
                    outbound_number = row["phone_number"]

        provider_inst = await get_telephony_provider(str(tenant_id))
        sip_domain = os.getenv("VOBIZ_SIP_DOMAIN") or "sip.livekit.cloud"

        
        await provider_inst.make_call(
            from_number=outbound_number,
            to_number=phone_number,
            sip_uri=f"sip:{room_name}@{sip_domain}"
        )
        logger.info(f"Dispatched follow-up call {follow_up_id} to {phone_number} using room {room_name}")
        await update_follow_up_status(follow_up_id, tenant_id, "COMPLETED")
    except Exception as e:
        logger.error(f"Failed to dial follow-up {follow_up_id}: {e}")
        await update_follow_up_status(follow_up_id, tenant_id, "FAILED")

async def process_scheduled_campaigns():
    """Poll for campaigns with status='scheduled' and trigger the campaign dispatcher."""
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT id, organization_id FROM campaigns WHERE status = 'scheduled'"
            ) as cursor:
                scheduled_campaigns = [dict(r) for r in await cursor.fetchall()]
        
        for camp in scheduled_campaigns:
            camp_id = camp["id"]
            org_id = camp["organization_id"]
            logger.info(f"Scheduler: Found scheduled campaign {camp_id}. Transitioning and starting...")
            from backend.app.services.campaign_dispatcher import campaign_dispatcher
            await campaign_dispatcher.start_campaign_dispatch(camp_id, org_id)
    except Exception as e:
        logger.error(f"Error in process_scheduled_campaigns: {e}")

async def process_pending_follow_ups():
    """Poll for due follow-ups and dispatch them."""
    due = await get_due_follow_ups()
    if not due:
        return
    
    logger.info(f"Found {len(due)} due follow-up(s) to process.")
    for fw in due:
        asyncio.create_task(dispatch_follow_up_call(fw))

async def start_scheduler_loop():
    """Main scheduler background loop running every 5 seconds."""
    logger.info("Starting central follow-up scheduler and email delivery daemon...")
    while True:
        try:
            await process_pending_follow_ups()
        except Exception as e:
            logger.error(f"Error in process_pending_follow_ups loop: {e}")
            
        try:
            await process_scheduled_campaigns()
        except Exception as e:
            logger.error(f"Error in process_scheduled_campaigns loop: {e}")
            
        try:
            await send_queued_emails()
        except Exception as e:
            logger.error(f"Error in send_queued_emails loop: {e}")
            
        await asyncio.sleep(5.0)
