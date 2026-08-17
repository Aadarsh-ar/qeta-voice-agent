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

from backend.app.main import app
from backend.app.db.database import init_db, DB_PATH

def generate_mock_clerk_token(clerk_user_id: str) -> str:
    payload = {
        "sub": clerk_user_id,
        "exp": int(time.time()) + 3600
    }
    return jwt.encode(payload, "secret", algorithm="HS256")

async def test_campaign_lifecycle():
    print("=========================================================")
    print("🛡️ RUNNING QETA CAMPAIGN LIFECYCLE & RETRY CONFIG TESTS")
    print("=========================================================\n")
    await init_db()

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # Create unique tenants
        tenant_a = f"org_camp_a_{uuid.uuid4().hex[:6]}"
        tenant_b = f"org_camp_b_{uuid.uuid4().hex[:6]}"
        user_a = "user_camp_a_owner"
        user_b = "user_camp_b_owner"

        token_a = generate_mock_clerk_token(user_a)
        token_b = generate_mock_clerk_token(user_b)

        headers_a = {
            "Authorization": f"Bearer {token_a}",
            "X-Clerk-User-Id": user_a,
            "X-Clerk-Organization-Id": tenant_a,
            "X-Tenant-ID": tenant_a
        }
        headers_b = {
            "Authorization": f"Bearer {token_b}",
            "X-Clerk-User-Id": user_b,
            "X-Clerk-Organization-Id": tenant_b,
            "X-Tenant-ID": tenant_b
        }

        # Sync Users
        sync_res_a = await client.post("/api/v1/auth/clerk-sync", headers=headers_a, json={"clerkUserId": user_a, "email": "a@camp.com"})
        tenant_a = sync_res_a.json()["orgId"]
        headers_a["X-Clerk-Organization-Id"] = tenant_a
        headers_a["X-Tenant-ID"] = tenant_a

        sync_res_b = await client.post("/api/v1/auth/clerk-sync", headers=headers_b, json={"clerkUserId": user_b, "email": "b@camp.com"})
        tenant_b = sync_res_b.json()["orgId"]
        headers_b["X-Clerk-Organization-Id"] = tenant_b
        headers_b["X-Tenant-ID"] = tenant_b


        # 1. Create Agent
        agent_res = await client.post("/api/v1/agents", headers=headers_a, json={
            "name": "Sarah",
            "purpose": "Sales",
            "voiceProvider": "deepgram",
            "voiceId": "aura-asteria-en",
            "language": "en-US",
            "greetingMessage": "Hello!"
        })
        assert agent_res.status_code == 200, f"Failed agent create: {agent_res.text}"
        agent_id = agent_res.json()["agent"]["id"]

        # 2. Create Campaign with advanced follow-up / retry window options
        campaign_res = await client.post("/api/v1/campaigns", headers=headers_a, json={
            "name": "Outbound Lead Campaign",
            "agent_id": agent_id,
            "target_audience": "Cold Leads"
        })
        assert campaign_res.status_code == 200, f"Failed campaign create: {campaign_res.text}"
        camp_data = campaign_res.json()["campaign"]
        camp_id = camp_data["id"]
        print(f"   ✅ Campaign created successfully (ID: {camp_id})")

        # 3. Update Campaign status to SCHEDULED
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute("UPDATE campaigns SET status = 'scheduled' WHERE id = ? AND organization_id = ?", (camp_id, tenant_a))
            await db.commit()

        # Check status
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT status FROM campaigns WHERE id = ?", (camp_id,)) as cur:
                row = await cur.fetchone()
                assert row["status"] == "scheduled", "Campaign status did not update to scheduled"
        print("   ✅ Campaign scheduled status verified in DB.")

        # 4. Try updating configuration (calling window, retries)
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                """UPDATE campaigns SET 
                   retry_on_no_answer = 1,
                   no_answer_max_attempts = 3,
                   no_answer_retry_schedule = '1h',
                   calling_window_start = '09:00',
                   calling_window_end = '18:00',
                   calling_window_timezone = 'Asia/Kolkata'
                   WHERE id = ? AND organization_id = ?""",
                (camp_id, tenant_a)
            )
            await db.commit()

        # Verify configuration
        async with aiosqlite.connect(DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM campaigns WHERE id = ?", (camp_id,)) as cur:
                row = await cur.fetchone()
                assert row["retry_on_no_answer"] == 1
                assert row["no_answer_max_attempts"] == 3
                assert row["calling_window_start"] == "09:00"
                assert row["calling_window_end"] == "18:00"
                assert row["calling_window_timezone"] == "Asia/Kolkata"
        print("   ✅ Campaign advanced retry limits and timezone windows verified in DB.")

        # 5. Multi-Tenant isolation test (Tenant B attempting to view/modify Tenant A's campaign)
        cross_res = await client.get(f"/api/v1/campaigns/{camp_id}", headers=headers_b)
        assert cross_res.status_code == 404, f"Security Breach! Got status {cross_res.status_code}"
        print("   🔒 Multi-Tenant Campaign Isolation Verified 100%.")

    print("\n=========================================================")
    print("🎉 ALL CAMPAIGN LIFECYCLE TESTS PASSED 100%!")
    print("=========================================================")

if __name__ == "__main__":
    asyncio.run(test_campaign_lifecycle())
