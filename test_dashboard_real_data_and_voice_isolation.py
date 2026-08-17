import asyncio
import sys
import os
import uuid
import httpx
import jwt
import time

# Add backend directory to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), 'backend')))

from backend.app.main import app

def generate_mock_clerk_token(clerk_user_id: str) -> str:
    payload = {
        "sub": clerk_user_id,
        "exp": int(time.time()) + 3600
    }
    return jwt.encode(payload, "secret", algorithm="HS256")

async def run_tests():
    print("===============================================================")
    print("🧪 RUNNING DASHBOARD REAL DATA & PER-AGENT VOICE ISOLATION TESTS")
    print("===============================================================\n")

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        
        suffix_a = uuid.uuid4().hex[:6]
        suffix_b = uuid.uuid4().hex[:6]
        user_a_clerk = f"user_org_a_owner_{suffix_a}"
        user_b_clerk = f"user_org_b_owner_{suffix_b}"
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

        # Sync User A
        suffix_a = uuid.uuid4().hex[:6]
        sync_res_a = await client.post("/api/v1/auth/clerk-sync", headers=org_a_headers, json={
            "clerkUserId": user_a_clerk,
            "email": f"owner-a-{suffix_a}@company-alpha.com"
        })
        assert sync_res_a.status_code == 200
        tenant_a_id = sync_res_a.json()["orgId"]
        org_a_headers["X-Clerk-Organization-Id"] = tenant_a_id
        org_a_headers["X-Tenant-ID"] = tenant_a_id

        # Sync User B
        suffix_b = uuid.uuid4().hex[:6]
        sync_res_b = await client.post("/api/v1/auth/clerk-sync", headers=org_b_headers, json={
            "clerkUserId": user_b_clerk,
            "email": f"owner-b-{suffix_b}@company-beta.com"
        })
        assert sync_res_b.status_code == 200
        tenant_b_id = sync_res_b.json()["orgId"]
        org_b_headers["X-Clerk-Organization-Id"] = tenant_b_id
        org_b_headers["X-Tenant-ID"] = tenant_b_id

        # 1. Zero Data Dashboard State for Brand New Org B
        print("1. Testing Zero-Data Dashboard State for Org B...")
        res_summary_b = await client.get("/api/v1/dashboard/summary", headers=org_b_headers)
        assert res_summary_b.status_code == 200, f"Dashboard summary failed: {res_summary_b.text}"
        data_summary_b = res_summary_b.json()["summary"]
        assert data_summary_b["calls_today"] == 0, f"Expected 0 calls, got {data_summary_b['calls_today']}"
        assert data_summary_b["interested_leads"] == 0, f"Expected 0 leads, got {data_summary_b['interested_leads']}"
        assert data_summary_b["appointments_booked"] == 0, f"Expected 0 appointments, got {data_summary_b['appointments_booked']}"
        assert data_summary_b["conversion_rate"] == 0.0, f"Expected 0.0 conversion rate, got {data_summary_b['conversion_rate']}"
        assert len(data_summary_b["agents"]) == 0, f"Expected 0 agents, got {len(data_summary_b['agents'])}"
        print("   ✅ Verified 100% zero-data state for Org B (No fake numbers).")

        # 2. Create Agent A (Voice A: Deepgram Asteria) and Agent B (Voice B: ElevenLabs Rachel) for Org A
        print("\n2. Creating Agent A (Voice A) and Agent B (Voice B) for Org A...")
        res_a = await client.post("/api/v1/agents", headers=org_a_headers, json={
            "name": "Sales Agent A",
            "purpose": "Sales",
            "voiceProvider": "deepgram",
            "voiceId": "aura-asteria-en",
            "greetingMessage": "Hello from Sales Agent A!"
        })
        assert res_a.status_code == 200
        agent_a = res_a.json()["agent"]
        agent_a_id = agent_a["id"]

        res_b = await client.post("/api/v1/agents", headers=org_a_headers, json={
            "name": "Support Agent B",
            "purpose": "Customer Support",
            "voiceProvider": "elevenlabs",
            "voiceId": "21m00Tcm4TlvDq8ikWAM",
            "greetingMessage": "Hello from Support Agent B!"
        })
        assert res_b.status_code == 200
        agent_b = res_b.json()["agent"]
        agent_b_id = agent_b["id"]
        print(f"   ✅ Agent A (Voice: {agent_a['voice_id']}) and Agent B (Voice: {agent_b['voice_id']}) created.")

        # 3. Verify Voice Independence & Persistence
        print("\n3. Verifying Per-Agent Voice Storage & Persistence...")
        get_a = await client.get(f"/api/v1/agents/{agent_a_id}", headers=org_a_headers)
        get_b = await client.get(f"/api/v1/agents/{agent_b_id}", headers=org_a_headers)
        v_a = get_a.json()["agent"]["voice_id"]
        v_b = get_b.json()["agent"]["voice_id"]
        assert v_a == "aura-asteria-en", f"Agent A voice error: {v_a}"
        assert v_b == "21m00Tcm4TlvDq8ikWAM", f"Agent B voice error: {v_b}"
        assert v_a != v_b, "Voice isolation failed!"
        print("   ✅ Voice A != Voice B verified.")

        # 4. Edit Agent A Voice to Voice C (Cartesia Sonic) and verify Agent B remains UNCHANGED
        print("\n4. Editing Agent A Voice to Voice C (f786b574-daa5-4673-aa0c-cbe3e8534c02 - Cartesia)...")
        patch_a = await client.patch(f"/api/v1/agents/{agent_a_id}", headers=org_a_headers, json={
            "voiceProvider": "cartesia",
            "voiceId": "f786b574-daa5-4673-aa0c-cbe3e8534c02"
        })
        assert patch_a.status_code == 200

        get_a_new = await client.get(f"/api/v1/agents/{agent_a_id}", headers=org_a_headers)
        get_b_still = await client.get(f"/api/v1/agents/{agent_b_id}", headers=org_a_headers)
        assert get_a_new.json()["agent"]["voice_id"] == "f786b574-daa5-4673-aa0c-cbe3e8534c02"
        assert get_b_still.json()["agent"]["voice_id"] == "21m00Tcm4TlvDq8ikWAM", "Agent B voice mutated unintentionally!"
        print("   ✅ Agent A updated to Voice C. Agent B remained UNCHANGED (21m00Tcm4TlvDq8ikWAM).")

        # 5. Execute Test Call for Agent A & Agent B and verify real call records update dashboard summary
        print("\n5. Executing Test Calls for Agent A & Agent B...")
        tc_a = await client.post(f"/api/v1/agents/{agent_a_id}/test-call", headers=org_a_headers, json={
            "phoneNumber": "+14155550101"
        })
        assert tc_a.status_code == 200

        tc_b = await client.post(f"/api/v1/agents/{agent_b_id}/test-call", headers=org_a_headers, json={
            "phoneNumber": "+14155550102"
        })
        assert tc_b.status_code == 200
        print("   ✅ Test calls dispatched for Agent A and Agent B.")

        # 6. Fetch Dashboard Summary for Org A and verify real metrics
        print("\n6. Fetching real Dashboard Summary for Org A...")
        res_summary_a = await client.get("/api/v1/dashboard/summary", headers=org_a_headers)
        assert res_summary_a.status_code == 200
        summary_a = res_summary_a.json()["summary"]
        print(f"   Calls Today: {summary_a['calls_today']}")
        print(f"   Active Agents: {summary_a['active_agents']}")
        print(f"   Recent Calls Count: {len(summary_a['recent_calls'])}")
        assert summary_a["calls_today"] >= 2, f"Expected at least 2 calls today, got {summary_a['calls_today']}"
        assert len(summary_a["agents"]) == 2, f"Expected 2 agents, got {len(summary_a['agents'])}"
        print("   ✅ Dashboard summary successfully calculated real database metrics for Org A.")

        # 7. Verify Multi-Tenant Security Isolation (Org B cannot access Org A dashboard or agent data)
        print("\n7. Verifying Multi-Tenant Security Isolation...")
        res_summary_b_again = await client.get("/api/v1/dashboard/summary", headers=org_b_headers)
        summary_b_again = res_summary_b_again.json()["summary"]
        assert summary_b_again["calls_today"] == 0, "Tenant leak detected! Org B saw Org A's calls!"
        assert len(summary_b_again["agents"]) == 0, "Tenant leak detected! Org B saw Org A's agents!"

        cross_agent_res = await client.get(f"/api/v1/agents/{agent_a_id}", headers=org_b_headers)
        assert cross_agent_res.status_code == 404, f"Tenant security breach! Got {cross_agent_res.status_code}"
        print("   🔒 Multi-tenant isolation verified 100% (Org B dashboard has 0 Org A data, cross-access 404).")

        print("\n===============================================================")
        print("🎉 ALL DASHBOARD REAL DATA & VOICE ISOLATION TESTS PASSED 100%!")
        print("===============================================================")

if __name__ == "__main__":
    asyncio.run(run_tests())
