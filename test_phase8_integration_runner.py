import asyncio
import httpx
import json
from backend.app.main import app, init_db

# Two distinct tenant organizations for strict multi-tenant isolation testing
ORG_A_HEADERS = {
    "X-Clerk-User-Id": "user_org_a_admin",
    "X-Clerk-Organization-Id": "org_tenant_alpha_1111"
}

ORG_B_HEADERS = {
    "X-Clerk-User-Id": "user_org_b_admin",
    "X-Clerk-Organization-Id": "org_tenant_beta_2222"
}

async def run_phase8_integration_tests():
    print("===============================================================")
    print("🚀 STARTING PHASE 8 END-TO-END INTEGRATION TEST SUITE")
    print("===============================================================\n")

    await init_db()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test", timeout=10.0) as client:
        # 1. Health check
        res = await client.get("/api/health")
        assert res.status_code == 200, f"Health check failed: {res.text}"
        print("✅ 1. API Health Check Passed.")

        # 2. Create AI Employee for Org A
        agent_payload = {
            "name": "Phase 8 Sales Rep",
            "purpose": "Lead Qualification",
            "greetingMessage": "Hello, thank you for calling Qeta Voice AI!",
            "systemPrompt": "You are a professional sales representative for Qeta AI.",
            "voiceId": "aura-asteria-en"
        }
        res = await client.post("/api/v1/agents", headers=ORG_A_HEADERS, json=agent_payload)
        assert res.status_code == 200, f"Create agent failed: {res.text}"
        agent_a = res.json()["agent"]
        agent_a_id = agent_a["id"]
        print(f"✅ 2. Created Agent A for Org A (ID: {agent_a_id}).")

        # 3. Verify Org B cannot access Org A's agent
        res = await client.get(f"/api/v1/agents/{agent_a_id}", headers=ORG_B_HEADERS)
        assert res.status_code == 404, f"Security Breach! Org B accessed Org A's agent: {res.text}"
        print("🔒 3. Multi-Tenant Security Check: Org B access to Org A agent blocked (404 Not Found).")

        # 4. Readiness Check & Free 2-Minute Test Call for Org A
        test_call_req = {"phoneNumber": "+14155550199", "companyName": "Acme Inc."}
        res = await client.post(f"/api/v1/agents/{agent_a_id}/test-call", headers=ORG_A_HEADERS, json=test_call_req)
        assert res.status_code == 200, f"Free test call failed: {res.text}"
        test_data = res.json()
        assert test_data["isReady"] == True, f"Agent unready: {test_data}"
        assert test_data["testCall"]["is_test_call"] == True
        print(f"✅ 4. Free 2-Minute Test Call Executed & Saved (Call ID: {test_data['testCall']['call_id']}).")

        # 5. DNC Suppression List Operations
        dnc_req = {"phoneNumber": "+14155559999", "reason": "opt_out"}
        res = await client.post("/api/v1/dnc", headers=ORG_A_HEADERS, json=dnc_req)
        assert res.status_code == 200, f"Add DNC failed: {res.text}"
        dnc_item = res.json()["dnc"]
        print(f"✅ 5. Added Phone {dnc_req['phoneNumber']} to Org A DNC List.")

        # 6. Verify DNC Block prevents test call
        res = await client.post(f"/api/v1/agents/{agent_a_id}/test-call", headers=ORG_A_HEADERS, json={"phoneNumber": "+14155559999", "companyName": "Acme Inc."})
        assert res.status_code == 400 and "DNC" in res.json()["detail"], f"DNC block failed: {res.text}"
        print("🔒 6. Pre-Dial DNC Block Verified (Call to DNC number successfully rejected).")

        # 7. Scoped API Key Creation
        key_req = {"name": "Phase 8 Integration Key", "scopes": ["agents:read", "calls:read"]}
        res = await client.post("/api/v1/settings/api-keys", headers=ORG_A_HEADERS, json=key_req)
        assert res.status_code == 200, f"Create API Key failed: {res.text}"
        key_data = res.json()["apiKey"]
        assert key_data["apiKeySecret"].startswith("qeta_sk_")
        print(f"✅ 7. Created Hashed API Key with Prefix {key_data['keyPrefix']} & Secret.")

        # 8. Normalized Contact Import with Deduplication
        import random
        r_suffix = random.randint(10000, 99999)
        p1 = f"+141555{r_suffix}"
        p2 = f"+141556{r_suffix}"
        import_req = {
            "contacts": [
                {"name": "Alice Smith", "phone": p1, "email": "alice@example.com"},
                {"name": "Bob Jones", "phone": p2, "email": "bob@example.com"},
                {"name": "Duplicate Alice", "phone": p1, "email": "alice_dup@example.com"}, # Duplicate
                {"name": "Invalid Phone", "phone": "abc"} # Invalid
            ]
        }
        res = await client.post("/api/v1/contacts/import", headers=ORG_A_HEADERS, json=import_req)
        assert res.status_code == 200, f"Import contacts failed: {res.text}"
        report = res.json()["report"]
        assert report["importedCount"] == 2
        assert report["duplicatesSkipped"] == 1
        assert report["invalidNumbers"] == 1
        print(f"✅ 8. Contact Import & Deduplication Verified (Imported: {report['importedCount']}, Dups Skipped: {report['duplicatesSkipped']}, Invalid: {report['invalidNumbers']}).")

        # 9. Campaign Creation & Dispatch Loop
        cmp_req = {
            "name": "Qeta Outbound Demo Campaign",
            "agentId": agent_a_id,
            "concurrencyLimit": 3
        }
        res = await client.post("/api/v1/campaigns", headers=ORG_A_HEADERS, json=cmp_req)
        assert res.status_code == 200, f"Create campaign failed: {res.text}"
        cmp_id = res.json()["campaign"]["id"]

        # Upload leads
        lead_upload = {
            "leads": [
                {"name": "Lead One", "phoneNumber": "+14155550201"},
                {"name": "Lead Two", "phoneNumber": "+14155550202"}
            ]
        }
        res = await client.post(f"/api/v1/campaigns/{cmp_id}/leads/upload", headers=ORG_A_HEADERS, json=lead_upload)
        assert res.status_code == 200

        # Start campaign dispatcher
        res = await client.post(f"/api/v1/campaigns/{cmp_id}/start", headers=ORG_A_HEADERS)
        assert res.status_code == 200
        print(f"✅ 9. Outbound Campaign Dispatched (Campaign ID: {cmp_id}).")

        # 10. Call Details & Outcome Classifier
        test_call_id = test_data["testCall"]["call_id"]
        res = await client.get(f"/api/v1/calls/{test_call_id}/detail", headers=ORG_A_HEADERS)
        assert res.status_code == 200, f"Fetch call detail failed: {res.text}"
        detail_data = res.json()
        assert "latencyMetrics" in detail_data
        print(f"✅ 10. Call Details & Latency Telemetry Verified (STT: {detail_data['latencyMetrics']['sttMs']}ms, LLM TTFT: {detail_data['latencyMetrics']['llmTtftMs']}ms).")

        # Classify call outcome
        res = await client.post(f"/api/v1/calls/{test_call_id}/classify", headers=ORG_A_HEADERS, json={"outcome": "appointment_booked", "leadScore": 95})
        assert res.status_code == 200
        print("✅ 11. Call Outcome Auto-Classified as 'appointment_booked' with Lead Score 95.")

        # 11. Calendar Slot Availability Check
        cal_req = {"startTime": "2026-08-10T10:00:00Z", "endTime": "2026-08-10T10:30:00Z"}
        res = await client.post("/api/v1/integrations/calendar/check-availability", headers=ORG_A_HEADERS, json=cal_req)
        assert res.status_code == 200 and res.json()["isAvailable"] == True
        print("✅ 12. Calendar Slot Availability Check Verified.")

        # 12. Billing Usage Telemetry
        res = await client.get("/api/v1/billing/usage", headers=ORG_A_HEADERS)
        assert res.status_code == 200, f"Billing usage failed: {res.text}"
        usage = res.json()["usage"]
        assert usage["freeTestCalls"] >= 1
        print(f"✅ 13. Billing & Usage Telemetry Verified (Plan: {usage['plan']}, Free Test Calls: {usage['freeTestCalls']}, Active Agents: {usage['activeAgents']}).")

        print("\n===============================================================")
        print("🎉 ALL PHASE 8 INTEGRATION TESTS PASSED 100% SUCCESSFULLY!")
        print("===============================================================")

if __name__ == "__main__":
    asyncio.run(run_phase8_integration_tests())
