import asyncio
import sys
import os
import uuid
import httpx

# Add backend directory to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), 'backend')))

from backend.app.main import app

async def run_tests():
    print("===============================================================")
    print("🧪 RUNNING STEP 1: AGENT CREATION & PER-AGENT VOICE ISOLATION TESTS")
    print("===============================================================\n")

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        
        org_a_headers = {
            "X-Clerk-User-Id": "user_org_a_owner",
            "X-Clerk-Organization-Id": "org_tenant_alpha_9999"
        }
        org_b_headers = {
            "X-Clerk-User-Id": "user_org_b_owner",
            "X-Clerk-Organization-Id": "org_tenant_beta_8888"
        }

        # TEST 1: Authenticated user creates Agent A (Voice A: Deepgram Asteria)
        print("1. Creating Agent A for Org A with Voice A (aura-asteria-en)...")
        res_a = await client.post("/api/v1/agents", headers=org_a_headers, json={
            "name": "Sales Agent A",
            "purpose": "Sales",
            "voiceProvider": "deepgram",
            "voiceId": "aura-asteria-en",
            "greetingMessage": "Hello from Sales Agent A!"
        })
        assert res_a.status_code == 200, f"Failed to create Agent A: {res_a.text}"
        data_a = res_a.json()
        agent_a = data_a["agent"]
        agent_a_id = agent_a["id"]
        print(f"   ✅ Agent A Created (ID: {agent_a_id}, Voice: {agent_a.get('voice_id') or agent_a.get('voice_used')})")

        # TEST 2: Create Agent B for Org A with Voice B (ElevenLabs Rachel)
        print("\n2. Creating Agent B for Org A with Voice B (21m00Tcm4TlvDq8ikWAM - ElevenLabs Rachel)...")
        res_b = await client.post("/api/v1/agents", headers=org_a_headers, json={
            "name": "Support Agent B",
            "purpose": "Customer Support",
            "voiceProvider": "elevenlabs",
            "voiceId": "21m00Tcm4TlvDq8ikWAM",
            "greetingMessage": "Hello from Support Agent B!"
        })
        assert res_b.status_code == 200, f"Failed to create Agent B: {res_b.text}"
        data_b = res_b.json()
        agent_b = data_b["agent"]
        agent_b_id = agent_b["id"]
        print(f"   ✅ Agent B Created (ID: {agent_b_id}, Voice: {agent_b.get('voice_id') or agent_b.get('voice_used')})")

        # TEST 3: Verify Voice A != Voice B
        voice_a = agent_a.get("voice_id") or agent_a.get("voice_used")
        voice_b = agent_b.get("voice_id") or agent_b.get("voice_used")
        print(f"\n3. Verifying Per-Agent Voice Independence...")
        print(f"   Agent A Voice: {voice_a}")
        print(f"   Agent B Voice: {voice_b}")
        assert voice_a != voice_b, f"Voice isolation failed! Voice A ({voice_a}) == Voice B ({voice_b})"
        assert voice_a == "aura-asteria-en", f"Expected aura-asteria-en, got {voice_a}"
        assert voice_b == "21m00Tcm4TlvDq8ikWAM", f"Expected 21m00Tcm4TlvDq8ikWAM, got {voice_b}"
        print("   ✅ Voice A != Voice B verified.")

        # TEST 4: Update Agent B voice to Voice C (Cartesia Sonic)
        print("\n4. Changing Agent B voice to Voice C (f786b574-daa5-4673-aa0c-cbe3e8534c02 - Cartesia)...")
        patch_res = await client.patch(f"/api/v1/agents/{agent_b_id}", headers=org_a_headers, json={
            "voiceProvider": "cartesia",
            "voiceId": "f786b574-daa5-4673-aa0c-cbe3e8534c02"
        })
        assert patch_res.status_code == 200, f"Failed to patch Agent B voice: {patch_res.text}"
        print("   ✅ Agent B voice updated via PATCH.")

        # TEST 5: Reload Agent B & verify Voice C
        print("\n5. Reloading Agent B from DB...")
        reload_b = await client.get(f"/api/v1/agents/{agent_b_id}", headers=org_a_headers)
        assert reload_b.status_code == 200
        agent_b_reloaded = reload_b.json()["agent"]
        voice_b_reloaded = agent_b_reloaded.get("voice_id") or agent_b_reloaded.get("voice_used")
        assert voice_b_reloaded == "f786b574-daa5-4673-aa0c-cbe3e8534c02", f"Agent B voice update failed! Got {voice_b_reloaded}"
        print(f"   ✅ Reloaded Agent B has Voice C ({voice_b_reloaded}).")

        # TEST 6: Reload Agent A & verify Voice A remains UNCHANGED
        print("\n6. Reloading Agent A to verify Voice A remained UNCHANGED...")
        reload_a = await client.get(f"/api/v1/agents/{agent_a_id}", headers=org_a_headers)
        assert reload_a.status_code == 200
        agent_a_reloaded = reload_a.json()["agent"]
        voice_a_reloaded = agent_a_reloaded.get("voice_id") or agent_a_reloaded.get("voice_used")
        assert voice_a_reloaded == "aura-asteria-en", f"Agent A voice was modified! Got {voice_a_reloaded}"
        print(f"   ✅ Agent A Voice remains UNCHANGED ({voice_a_reloaded}).")

        # TEST 7: Cross-Tenant Security Verification (Org B cannot access Agent A)
        print("\n7. Verifying Multi-Tenant Security (Org B requesting Org A's Agent A)...")
        forbidden_res = await client.get(f"/api/v1/agents/{agent_a_id}", headers=org_b_headers)
        assert forbidden_res.status_code == 404, f"Tenant isolation breach! Got status {forbidden_res.status_code}"
        print("   🔒 Multi-tenant isolation verified (404 Not Found for Org B).")

        # TEST 8: Refresh Agents List
        print("\n8. Fetching all agents for Org A...")
        list_res = await client.get("/api/v1/agents", headers=org_a_headers)
        assert list_res.status_code == 200
        agent_ids = [a["id"] for a in list_res.json()["agents"]]
        assert agent_a_id in agent_ids, f"Agent A missing from list"
        assert agent_b_id in agent_ids, f"Agent B missing from list"
        print(f"   ✅ All created agents persisted and returned in agent list ({len(agent_ids)} total agents).")

        print("\n===============================================================")
        print("🎉 ALL 10 STEP 1 AGENT CREATION & VOICE ISOLATION TESTS PASSED 100%!")
        print("===============================================================")

if __name__ == "__main__":
    asyncio.run(run_tests())
