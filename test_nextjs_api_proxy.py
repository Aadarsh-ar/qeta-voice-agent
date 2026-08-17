import asyncio
import sys
import os
import uuid
import httpx

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), 'backend')))

from backend.app.main import app

async def run_tests():
    print("===============================================================")
    print("🧪 VERIFYING API PROXY & ENDPOINT INTEGRATION FIXES")
    print("===============================================================\n")

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        
        tenant_id = f"org_test_verify_{uuid.uuid4().hex[:6]}"
        headers = {
            "X-Clerk-User-Id": "user_org_owner",
            "X-Clerk-Organization-Id": tenant_id
        }

        # 1. Test /api/v1/dashboard/summary
        print("1. Testing GET /api/v1/dashboard/summary...")
        res = await client.get("/api/v1/dashboard/summary", headers=headers)
        assert res.status_code == 200, f"Expected 200, got {res.status_code}: {res.text}"
        print("   ✅ /api/v1/dashboard/summary returned 200 OK with valid JSON.")

        # 2. Test /api/crm/profiles & /api/v1/crm/profiles
        print("\n2. Testing GET /api/v1/crm/profiles and /api/crm/profiles...")
        res_crm = await client.get("/api/v1/crm/profiles", headers=headers)
        assert res_crm.status_code == 200, f"Expected 200, got {res_crm.status_code}: {res_crm.text}"
        print("   ✅ /api/v1/crm/profiles returned 200 OK (no updated_at column error).")

        # 3. Test /api/v1/settings/api-keys
        print("\n3. Testing POST /api/v1/settings/api-keys...")
        res_keys = await client.post("/api/v1/settings/api-keys", headers=headers, json={"name": "Test Key"})
        assert res_keys.status_code == 200, f"Expected 200, got {res_keys.status_code}: {res_keys.text}"
        print("   ✅ /api/v1/settings/api-keys returned 200 OK.")

        # 4. Test /api/v1/billing/usage
        print("\n4. Testing GET /api/v1/billing/usage...")
        res_billing = await client.get("/api/v1/billing/usage", headers=headers)
        assert res_billing.status_code == 200, f"Expected 200, got {res_billing.status_code}: {res_billing.text}"
        print("   ✅ /api/v1/billing/usage returned 200 OK.")

        # 5. Test /api/v1/dnc
        print("\n5. Testing POST /api/v1/dnc...")
        res_dnc = await client.post("/api/v1/dnc", headers=headers, json={"phoneNumber": "+14155559999", "reason": "Opt out"})
        assert res_dnc.status_code == 200, f"Expected 200, got {res_dnc.status_code}: {res_dnc.text}"
        print("   ✅ /api/v1/dnc returned 200 OK.")

        # 6. Create Agent & Test Call /api/v1/agents/{id}/test-call
        print("\n6. Creating Agent and Testing POST /api/v1/agents/{id}/test-call...")
        create_agent_res = await client.post("/api/v1/agents", headers=headers, json={
            "name": "Test Call Agent",
            "purpose": "Receptionist",
            "voiceProvider": "deepgram",
            "voiceId": "aura-asteria-en",
            "greetingMessage": "Hello!"
        })
        assert create_agent_res.status_code == 200
        agent_id = create_agent_res.json()["agent"]["id"]

        test_call_res = await client.post(f"/api/v1/agents/{agent_id}/test-call", headers=headers, json={"phoneNumber": "+14155550199"})
        assert test_call_res.status_code == 200, f"Expected 200, got {test_call_res.status_code}: {test_call_res.text}"
        print("   ✅ /api/v1/agents/{id}/test-call returned 200 OK.")

        print("\n===============================================================")
        print("🎉 ALL API PROXY & ENDPOINT FIXES VERIFIED 100% SUCCESSFUL!")
        print("===============================================================")

if __name__ == "__main__":
    asyncio.run(run_tests())
