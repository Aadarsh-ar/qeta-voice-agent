import asyncio
import sys
import os
import uuid
import httpx
import jwt
import time
import json
import random

# Add root directory to sys.path
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from backend.app.main import app

def generate_mock_clerk_token(clerk_user_id: str) -> str:
    payload = {
        "sub": clerk_user_id,
        "exp": int(time.time()) + 3600
    }
    return jwt.encode(payload, "secret", algorithm="HS256")

async def run_free_test_call_tests():
    print("==================================================================")
    print("🧪 RUNNING QETA FREE 2-MINUTE TEST CALL & CONTEXT INTEGRATION TESTS")
    print("==================================================================\n")

    # Clean database tables before testing
    from backend.app.db.database import init_db, DB_PATH
    await init_db()
    
    import aiosqlite
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM test_call_allowance")
        await db.execute("DELETE FROM test_call_sessions")
        await db.execute("DELETE FROM transcripts")
        await db.commit()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        
        # 1. Setup Tenant A and Tenant B
        user_a_clerk = f"user_org_a_{uuid.uuid4().hex[:6]}"
        user_b_clerk = f"user_org_b_{uuid.uuid4().hex[:6]}"
        token_a = generate_mock_clerk_token(user_a_clerk)
        token_b = generate_mock_clerk_token(user_b_clerk)

        org_a_headers = {
            "Authorization": f"Bearer {token_a}",
            "X-Clerk-User-Id": user_a_clerk
        }
        org_b_headers = {
            "Authorization": f"Bearer {token_b}",
            "X-Clerk-User-Id": user_b_clerk
        }

        # Sync Users to establish database tenants
        sync_res_a = await client.post("/api/v1/auth/clerk-sync", headers=org_a_headers, json={
            "clerkUserId": user_a_clerk,
            "email": f"owner-a-{uuid.uuid4().hex[:6]}@company-a.com"
        })
        tenant_a_id = sync_res_a.json()["orgId"]
        org_a_headers["X-Clerk-Organization-Id"] = tenant_a_id
        org_a_headers["X-Tenant-ID"] = tenant_a_id

        sync_res_b = await client.post("/api/v1/auth/clerk-sync", headers=org_b_headers, json={
            "clerkUserId": user_b_clerk,
            "email": f"owner-b-{uuid.uuid4().hex[:6]}@company-b.com"
        })
        tenant_b_id = sync_res_b.json()["orgId"]
        org_b_headers["X-Clerk-Organization-Id"] = tenant_b_id
        org_b_headers["X-Tenant-ID"] = tenant_b_id

        print(f"✅ Synced users. Tenant A: {tenant_a_id}, Tenant B: {tenant_b_id}")

        # Create mock agents for Tenant A and Tenant B
        from backend.app.db.database import create_agent
        agent_a_id = f"agent_{uuid.uuid4().hex[:8]}"
        agent_a = await create_agent(
            agent_id=agent_a_id,
            name="Sarah",
            system_prompt="Dental FAQs",
            voice_provider="deepgram",
            voice_used="aura-asteria-en",
            tenant_id=tenant_a_id
        )

        agent_b_id = f"agent_{uuid.uuid4().hex[:8]}"
        agent_b = await create_agent(
            agent_id=agent_b_id,
            name="John",
            system_prompt="Technical help",
            voice_provider="deepgram",
            voice_used="aura-orion-en",
            tenant_id=tenant_b_id
        )
        print(f"✅ Created Agent A: {agent_a_id} and Agent B: {agent_b_id}")

        # Test 1: Telephony configuration missing checks
        print("\n1. Testing Telephony Unconfigured Alert...")
        # Temporarily clear provider keys to verify exception handling
        old_provider = os.environ.pop("TELEPHONY_PROVIDER", None)
        old_auth = os.environ.pop("VOBIZ_X_AUTH_ID", None)
        
        unconf_res = await client.post(
            f"/api/v1/agents/{agent_a_id}/test-call",
            headers=org_a_headers,
            json={
                "phoneNumber": "+911171366938",
                "companyName": "Acme Dental",
                "companyDescription": "Cosmetic dentist care",
                "saveToProfile": False
            }
        )
        assert unconf_res.status_code == 503, unconf_res.text
        assert "Real test calling is not configured yet." in unconf_res.json()["error"]
        print("   ✅ Service Unavailable 503 error successfully verified.")

        # Restore env keys for real integration path testing
        os.environ["TELEPHONY_PROVIDER"] = "vobiz"
        os.environ["VOBIZ_X_AUTH_ID"] = "mock_auth_id"
        os.environ["VOBIZ_X_AUTH_TOKEN"] = "mock_auth_token"
        os.environ["VOBIZ_OUTBOUND_NUMBER"] = "+911171366938"

        # Test 2: Phone number validation & normalization
        print("\n2. Testing Phone Number Validation & Normalization...")
        invalid_phone_res = await client.post(
            f"/api/v1/agents/{agent_a_id}/test-call",
            headers=org_a_headers,
            json={
                "phoneNumber": "invalid-phone",
                "companyName": "Acme Dental",
                "companyDescription": "Cosmetic dentist care",
                "saveToProfile": False
            }
        )
        assert invalid_phone_res.status_code == 400, invalid_phone_res.text
        print("   ✅ Invalid phone rejection successfully verified.")

        # Test 3: Successful free test call dispatch
        print("\n3. Testing Successful Test Call Dispatch...")
        # Mock provider make_call to avoid actual SIP network calls
        mock_make_call_called = False
        async def mock_make_call(self, from_number, to_number, sip_uri):
            nonlocal mock_make_call_called
            mock_make_call_called = True
            print(f"      [Mock Telecom] Dialing from {from_number} to {to_number} via SIP URI {sip_uri}")
            return "call_sid_123"

        from backend.app.services.telephony_provider import VobizTelephonyProvider
        VobizTelephonyProvider.make_call = mock_make_call

        dispatch_res = await client.post(
            f"/api/v1/agents/{agent_a_id}/test-call",
            headers=org_a_headers,
            json={
                "phoneNumber": "+91 99999 88888",  # Spaces will be cleaned
                "companyName": "Acme Dental",
                "companyDescription": "We provide cosmetic family dentistry",
                "companyNotes": "Book consultation calls",
                "saveToProfile": True
            }
        )
        assert dispatch_res.status_code == 200, dispatch_res.text
        res_data = dispatch_res.json()
        assert res_data["success"] is True
        session_id = res_data["sessionId"]
        room_name = res_data["roomName"]
        assert mock_make_call_called is True
        print(f"   ✅ Real Telephony make_call triggered successfully. Session: {session_id}")

        # Check if permanent profile was saved since saveToProfile = True
        from backend.app.db.database import get_organization_profile
        org_profile = await get_organization_profile(tenant_a_id)
        assert org_profile["name"] == "Acme Dental"
        assert org_profile["company_description"] == "We provide cosmetic family dentistry"
        print("   ✅ Permanent company profile update verified successfully.")

        # Test 4: Dynamic trial allowance depletion
        print("\n4. Testing Trial Allowance depletion (2nd attempt blocked)...")
        block_res = await client.post(
            f"/api/v1/agents/{agent_a_id}/test-call",
            headers=org_a_headers,
            json={
                "phoneNumber": "+919999988888",
                "companyName": "Acme Dental",
                "companyDescription": "We provide cosmetic family dentistry",
                "saveToProfile": False
            }
        )
        assert block_res.status_code == 400, block_res.text
        assert "already used your free test call allowance" in block_res.json()["detail"]
        print("   ✅ Trial limit exhaustion verified successfully.")

        # Test 5: Worker Speech Normalization Layer
        print("\n5. Testing worker TTS company name normalization...")
        from agent import normalize_company_name_for_speech
        assert normalize_company_name_for_speech("Acme Dental Inc.") == "Acme Dental Incorporated"
        assert normalize_company_name_for_speech("QETA") == "Q. E. T. A."
        print("   ✅ TTS Speech normalization layer verified successfully.")

        # Test 6: Simulating worker disconnect & saving real transcript
        print("\n6. Testing Worker transcript and status save on disconnect...")
        from backend.app.db.database import save_test_call_transcript
        mock_transcript = [
            {"role": "agent", "text": "Hi! I'm Sarah, the AI assistant for Acme Dental. Thanks for trying Qeta.", "timestamp": 0.8},
            {"role": "user", "text": "Hi Sarah, do you do teeth cleaning?", "timestamp": 5.4},
            {"role": "agent", "text": "Yes, we offer complete hygiene and cleaning services. Would you like to schedule one?", "timestamp": 10.2}
        ]
        
        await save_test_call_transcript(
            session_id=session_id,
            organization_id=tenant_a_id,
            agent_id=agent_a_id,
            room_name=room_name,
            duration_seconds=32.5,
            transcript=mock_transcript
        )
        print("   ✅ Transcript turns written to database successfully.")

        # Retrieve test call session details
        details_res = await client.get(f"/api/v1/test-call/sessions/{session_id}", headers=org_a_headers)
        assert details_res.status_code == 200, details_res.text
        session_info = details_res.json()
        assert session_info["status"] == "completed"
        assert session_info["duration_seconds"] == 32.5
        assert len(session_info["transcript"]) == 3
        assert session_info["transcript"][0]["role"] == "agent"
        print("   ✅ Details endpoint fetched real duration and transcript successfully.")

        # Test 7: Multi-tenant Security Isolation
        print("\n7. Testing Multi-tenant Security Isolation (Tenant B query Tenant A)...")
        # Tenant B tries to fetch Tenant A's session details
        leak_res = await client.get(f"/api/v1/test-call/sessions/{session_id}", headers=org_b_headers)
        assert leak_res.status_code == 404, leak_res.text
        print("   ✅ Multi-tenant isolation verified (Tenant B returned 404 for Tenant A's session).")

    print("\n==================================================================")
    print("🎉 ALL FREE TEST CALL INTEGRATION TESTS PASSED 100%!")
    print("==================================================================")

if __name__ == "__main__":
    asyncio.run(run_free_test_call_tests())
