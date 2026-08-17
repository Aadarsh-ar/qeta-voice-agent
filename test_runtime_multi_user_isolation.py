import asyncio
import sys
import os
import uuid
import httpx
import jwt
import time
from typing import Dict, Any

# Add root directory to sys.path
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from backend.app.main import app

def generate_mock_clerk_token(clerk_user_id: str) -> str:
    payload = {
        "sub": clerk_user_id,
        "exp": int(time.time()) + 3600
    }
    return jwt.encode(payload, "secret", algorithm="HS256")

async def run_multi_user_isolation_tests():
    print("===============================================================")
    print("🧪 RUNNING RUNTIME MULTI-USER IDENTITY ISOLATION TESTS")
    print("===============================================================\n")

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        
        suffix_a = uuid.uuid4().hex[:6]
        suffix_b = uuid.uuid4().hex[:6]
        user_a_id = f"user_alpha_{suffix_a}"
        user_b_id = f"user_beta_{suffix_b}"
        email_a = f"user-a-{suffix_a}@qeta.com"
        email_b = f"user-b-{suffix_b}@qeta.com"
        
        token_a = generate_mock_clerk_token(user_a_id)
        token_b = generate_mock_clerk_token(user_b_id)
        
        headers_a = {
            "Authorization": f"Bearer {token_a}",
            "X-Clerk-User-Id": user_a_id
        }
        headers_b = {
            "Authorization": f"Bearer {token_b}",
            "X-Clerk-User-Id": user_b_id
        }

        # 1. Sync User A
        print("1. Synchronizing User A...")
        sync_a = await client.post("/api/v1/auth/clerk-sync", headers=headers_a, json={
            "clerkUserId": user_a_id,
            "email": email_a
        })
        assert sync_a.status_code == 200, f"Sync A failed: {sync_a.text}"
        org_a_id = sync_a.json()["orgId"]
        headers_a["X-Clerk-Organization-Id"] = org_a_id
        headers_a["X-Tenant-ID"] = org_a_id
        print(f"   ✅ User A synced to Org A: {org_a_id}")

        # 2. Sync User B
        print("\n2. Synchronizing User B...")
        sync_b = await client.post("/api/v1/auth/clerk-sync", headers=headers_b, json={
            "clerkUserId": user_b_id,
            "email": email_b
        })
        assert sync_b.status_code == 200, f"Sync B failed: {sync_b.text}"
        org_b_id = sync_b.json()["orgId"]
        headers_b["X-Clerk-Organization-Id"] = org_b_id
        headers_b["X-Tenant-ID"] = org_b_id
        print(f"   ✅ User B synced to Org B: {org_b_id}")
        
        # Verify Org A != Org B
        assert org_a_id != org_b_id, "Tenant IDs must not match!"

        # 3. User A creates an Agent
        print("\n3. User A creating Agent A...")
        res_agent_a = await client.post("/api/v1/agents", headers=headers_a, json={
            "name": "Sarah Agent A",
            "purpose": "Sales",
            "voiceProvider": "deepgram",
            "voiceId": "aura-asteria-en",
            "greetingMessage": "Hello from Agent A!"
        })
        assert res_agent_a.status_code == 200, f"Agent creation failed: {res_agent_a.text}"
        agent_a = res_agent_a.json()["agent"]
        agent_a_id = agent_a["id"]
        print(f"   ✅ Agent A created: {agent_a_id}")

        # 4. User A creates CRM contact
        print("\n4. User A creating CRM Contact A...")
        res_crm_a = await client.post("/api/v1/crm/profiles", headers=headers_a, json={
            "phoneNumber": "+1234567890",
            "fullName": "John Doe A",
            "email": "john-a@doe.com",
            "stage": "lead",
            "leadScore": 80
        })
        assert res_crm_a.status_code == 200
        crm_a = res_crm_a.json()["profile"]
        crm_a_id = crm_a["id"]
        print(f"   ✅ CRM Contact A created: {crm_a_id}")

        # 5. User A creates Campaign
        print("\n5. User A creating Campaign A...")
        res_camp_a = await client.post("/api/v1/campaigns", headers=headers_a, json={
            "name": "Campaign A",
            "agentId": agent_a_id,
            "prompt": "Say hello",
            "voice": "aura-asteria-en"
        })
        assert res_camp_a.status_code == 200
        camp_a = res_camp_a.json()["campaign"]
        camp_a_id = camp_a["id"]
        print(f"   ✅ Campaign A created: {camp_a_id}")

        # 6. Verify User B initially sees 0 records
        print("\n6. Verifying User B has 0 records...")
        # Dashboard summary
        sum_b = await client.get("/api/v1/dashboard/summary", headers=headers_b)
        assert sum_b.status_code == 200
        data_sum_b = sum_b.json()["summary"]
        assert len(data_sum_b["agents"]) == 0
        assert len(data_sum_b["campaigns"]) == 0
        assert data_sum_b["calls_today"] == 0
        assert data_sum_b["interested_leads"] == 0
        print("   ✅ User B dashboard summary has 0 records")

        # Agents list
        agents_b = await client.get("/api/v1/agents", headers=headers_b)
        assert agents_b.status_code == 200
        assert len(agents_b.json()["agents"]) == 0
        print("   ✅ User B agents list is empty")

        # Campaigns list
        camps_b = await client.get("/api/v1/campaigns", headers=headers_b)
        assert camps_b.status_code == 200
        assert len(camps_b.json()["campaigns"]) == 0
        print("   ✅ User B campaigns list is empty")

        # CRM list
        crm_b = await client.get("/api/v1/crm/profiles", headers=headers_b)
        assert crm_b.status_code == 200
        assert len(crm_b.json()["profiles"]) == 0
        print("   ✅ User B CRM list is empty")

        # 7. Test Cross-Tenant Access (B tries to access A's resources)
        print("\n7. Verifying User B cannot access or manipulate User A's resources...")
        
        # GET Agent A
        get_agent = await client.get(f"/api/v1/agents/{agent_a_id}", headers=headers_b)
        assert get_agent.status_code == 404, f"Expected 404, got {get_agent.status_code}"
        
        # ACTIVATE Agent A
        act_agent = await client.post(f"/api/v1/agents/{agent_a_id}/activate", headers=headers_b)
        assert act_agent.status_code == 404
        
        # TEST CALL Agent A
        test_call = await client.post(f"/api/v1/agents/{agent_a_id}/test-call", headers=headers_b, json={"phoneNumber": "+1234567890", "companyName": "Acme Inc."})
        assert test_call.status_code == 404
        
        # DELETE Agent A
        del_agent = await client.delete(f"/api/v1/agents/{agent_a_id}", headers=headers_b)
        assert del_agent.status_code == 404
        
        # GET Campaign A
        get_camp = await client.get(f"/api/v1/campaigns/{camp_a_id}", headers=headers_b)
        assert get_camp.status_code == 404
        
        # START Campaign A
        start_camp = await client.post(f"/api/v1/campaigns/{camp_a_id}/start", headers=headers_b)
        assert start_camp.status_code == 404
        
        # PAUSE Campaign A
        pause_camp = await client.post(f"/api/v1/campaigns/{camp_a_id}/pause", headers=headers_b)
        assert pause_camp.status_code == 404

        # DELETE Campaign A
        del_camp = await client.delete(f"/api/v1/campaigns/{camp_a_id}", headers=headers_b)
        assert del_camp.status_code == 404

        # GET CRM Profile A
        get_crm = await client.get(f"/api/v1/crm/profiles/{crm_a_id}", headers=headers_b)
        assert get_crm.status_code == 404

        # PATCH CRM Profile A stage
        patch_crm = await client.patch(f"/api/v1/crm/profiles/{crm_a_id}/stage", headers=headers_b, json={"stage": "won"})
        assert patch_crm.status_code == 404

        # DELETE CRM Profile A
        del_crm = await client.delete(f"/api/v1/crm/profiles/{crm_a_id}", headers=headers_b)
        assert del_crm.status_code == 404

        print("   ✅ All unauthorized cross-tenant requests blocked with 404 Not Found.")
        
        # 8. User B creates B resources and verify User A cannot access them
        print("\n8. User B creating resources...")
        res_agent_b = await client.post("/api/v1/agents", headers=headers_b, json={
            "name": "David Agent B",
            "purpose": "Sales",
            "voiceProvider": "elevenlabs",
            "voiceId": "21m00Tcm4TlvDq8ikWAM",
            "greetingMessage": "Hello from Agent B!"
        })
        assert res_agent_b.status_code == 200
        agent_b = res_agent_b.json()["agent"]
        agent_b_id = agent_b["id"]
        
        # Verify User A cannot access B's agent
        get_agent_b = await client.get(f"/api/v1/agents/{agent_b_id}", headers=headers_a)
        assert get_agent_b.status_code == 404
        print("   ✅ User A blocked from accessing User B's resources.")

        print("\n🎉 RUNTIME MULTI-USER IDENTITY ISOLATION TESTS PASSED 100%!")

if __name__ == "__main__":
    asyncio.run(run_multi_user_isolation_tests())
