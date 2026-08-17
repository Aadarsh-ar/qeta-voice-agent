import asyncio
import sys
import os
import uuid
import jwt
import time
import httpx
import aiosqlite

# Add root directory to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")))
from dotenv import load_dotenv
load_dotenv()
print(f"DEBUG: ENCRYPTION_KEY in test script = {os.getenv('ENCRYPTION_KEY')}")



from backend.app.main import app
from backend.app.db.database import init_db, DB_PATH

def generate_mock_clerk_token(clerk_user_id: str) -> str:
    payload = {
        "sub": clerk_user_id,
        "exp": int(time.time()) + 3600
    }
    return jwt.encode(payload, "secret", algorithm="HS256")

async def test_campaign_dispatch():
    print("=========================================================")
    print("🚀 RUNNING QETA CAMPAIGN BACKGROUND DISPATCHER TESTS")
    print("=========================================================\n")
    await init_db()

    # Mock telephony provider to intercept make_call
    calls_dialed = []
    async def mock_make_call(self, from_number, to_number, sip_uri):
        print(f"      [Mock Telecom] Dispatching call from {from_number} to {to_number} via SIP URI {sip_uri}")
        calls_dialed.append((from_number, to_number))
        return "call_sid_dispatch_123"

    from backend.app.services.telephony_provider import VobizTelephonyProvider
    VobizTelephonyProvider.make_call = mock_make_call

    # Mock LiveKit agent dispatch create
    dispatches_created = []
    class MockAgentDispatch:
        async def create_dispatch(self, req):
            print(f"      [Mock LiveKit] Created agent dispatch for room: {req.room}")
            dispatches_created.append(req)
            return type('obj', (object,), {'id': 'dispatch_id'})

    class MockLiveKitAPI:
        def __init__(self, **kwargs):
            self.agent_dispatch = MockAgentDispatch()
        async def aclose(self):
            pass

    import livekit.api as lk_api
    lk_api.LiveKitAPI = MockLiveKitAPI

    # Force sandbox auth config for test
    os.environ["TELEPHONY_PROVIDER"] = "vobiz"
    os.environ["VOBIZ_X_AUTH_ID"] = "mock_auth_id"
    os.environ["VOBIZ_X_AUTH_TOKEN"] = "mock_auth_token"
    os.environ["VOBIZ_OUTBOUND_NUMBER"] = "+911171366938"

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # Create unique tenant
        tenant_id = f"org_dispatch_{uuid.uuid4().hex[:6]}"
        user_id = "user_dispatch_owner"
        token = generate_mock_clerk_token(user_id)

        headers = {
            "Authorization": f"Bearer {token}",
            "X-Clerk-User-Id": user_id,
            "X-Clerk-Organization-Id": tenant_id,
            "X-Tenant-ID": tenant_id
        }

        # Sync User & Setup initial credits
        sync_res = await client.post("/api/v1/auth/clerk-sync", headers=headers, json={"clerkUserId": user_id, "email": "dispatch@camp.com"})
        tenant_id = sync_res.json()["orgId"]
        headers["X-Clerk-Organization-Id"] = tenant_id
        headers["X-Tenant-ID"] = tenant_id

        # Seed provider connection for the dynamic tenant ID
        from backend.app.core.security import encrypt_data
        import json
        test_creds = json.dumps({"auth_id": "mock_auth_id", "auth_token": "mock_auth_token", "sandbox_mode": True})
        enc_creds = encrypt_data(test_creds)
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                """INSERT OR REPLACE INTO telephony_provider_connections 
                   (id, organization_id, provider, status, encrypted_credentials)
                   VALUES (?, ?, 'vobiz', 'connected', ?)""",
                (f"conn_{str(tenant_id)[:8]}", str(tenant_id), enc_creds)
            )

            await db.commit()


        # Setup wallet balance to ₹500
        from backend.app.services.wallet_service import credit
        await credit(
            organization_id=str(tenant_id),
            amount=500.0,
            ledger_type="deposit",
            description="Test credit"
        )



        # 1. Create Agent
        agent_res = await client.post("/api/v1/agents", headers=headers, json={
            "name": "Sarah",
            "purpose": "Sales",
            "voiceProvider": "deepgram",
            "voiceId": "aura-asteria-en",
            "language": "en-US",
            "greetingMessage": "Hello!"
        })
        assert agent_res.status_code == 200, f"Failed agent create: {agent_res.text}"
        agent_id = agent_res.json()["agent"]["id"]

        # 2. Create Campaign
        campaign_res = await client.post("/api/v1/campaigns", headers=headers, json={
            "name": "Outbound Lead Dispatch Campaign",
            "agent_id": agent_id,
            "target_audience": "Cold Leads"
        })
        assert campaign_res.status_code == 200, f"Failed campaign create: {campaign_res.text}"
        camp_id = campaign_res.json()["campaign"]["id"]

        # 3. Add Leads to Campaign
        leads_res = await client.post(f"/api/v1/campaigns/{camp_id}/leads/upload", headers=headers, json={
            "leads": [
                {"name": "Alice Smith", "phoneNumber": "+919999911111", "customVariables": {"key": "val1"}},
                {"name": "Bob Jones", "phoneNumber": "+919999922222", "customVariables": {"key": "val2"}}
            ]
        })

        assert leads_res.status_code == 200, f"Failed uploading leads: {leads_res.text}"

        print("   ✅ Created campaign and uploaded two leads successfully.")

        # 4. Update status to scheduled
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("UPDATE campaigns SET status = 'scheduled' WHERE id = ? AND organization_id = ?", (camp_id, tenant_id))
            await db.commit()

        # 5. Run scheduled campaign processing manually
        from backend.app.services.followup_scheduler import process_scheduled_campaigns
        print("   🔍 Executing scheduler loop iteration...")
        await process_scheduled_campaigns()

        # Give dispatcher loop small window to spawn coroutines
        await asyncio.sleep(0.5)

        # 6. Verifications
        assert len(calls_dialed) == 2, f"Expected 2 dialed calls, got {len(calls_dialed)}"
        assert len(dispatches_created) == 2, f"Expected 2 agent dispatches, got {len(dispatches_created)}"
        print("   ✅ LiveKit dispatches and telecom dialing triggered for Alice and Bob.")

        # Check lead status in db
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT status FROM campaign_leads WHERE campaign_id = ?", (camp_id,)) as cur:
                leads_status = [row["status"] for row in await cur.fetchall()]
                for s in leads_status:
                    assert s == "calling", f"Expected lead status to be 'calling', got '{s}'"
        print("   ✅ Leads status set to 'calling' in database.")

        # Check campaign status is running
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT status FROM campaigns WHERE id = ?", (camp_id,)) as cur:
                row = await cur.fetchone()
                assert row["status"] == "running", f"Expected campaign status 'running', got '{row['status']}'"
        print("   ✅ Campaign status updated to 'running' in database.")

        # Cleanup background tasks
        from backend.app.services.campaign_dispatcher import campaign_dispatcher
        await campaign_dispatcher.pause_campaign_dispatch(camp_id, tenant_id)

    print("\n=========================================================")
    print("🎉 ALL CAMPAIGN DISPATCH TESTS PASSED 100%!")
    print("=========================================================")

if __name__ == "__main__":
    asyncio.run(test_campaign_dispatch())
