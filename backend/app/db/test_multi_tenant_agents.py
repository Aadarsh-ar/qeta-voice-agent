import asyncio
import httpx
import uuid

async def main():
    print("==================================================")
    print("TESTING MULTI-TENANT AI AGENT ISOLATION & LIFECYCLE")
    print("==================================================")

    clerk_id_a = f"user_org_a_{uuid.uuid4().hex[:6]}"
    email_a = f"{clerk_id_a}@qeta.in"

    clerk_id_b = f"user_org_b_{uuid.uuid4().hex[:6]}"
    email_b = f"{clerk_id_b}@qeta.in"

    async with httpx.AsyncClient(timeout=30.0) as client:
        # 1. Sync & Provision Organization A
        res_a = await client.post("http://localhost:8080/api/v1/auth/clerk-sync", 
            json={"clerkUserId": clerk_id_a, "email": email_a},
            headers={"Authorization": f"Bearer clerk_jwt_{clerk_id_a}"}
        )
        assert res_a.status_code == 200, f"Org A Sync Failed: {res_a.text}"
        org_a_id = res_a.json()["orgId"]
        print(f"✅ Organization A Provisioned: {org_a_id}")

        # 2. Sync & Provision Organization B
        res_b = await client.post("http://localhost:8080/api/v1/auth/clerk-sync", 
            json={"clerkUserId": clerk_id_b, "email": email_b},
            headers={"Authorization": f"Bearer clerk_jwt_{clerk_id_b}"}
        )
        assert res_b.status_code == 200, f"Org B Sync Failed: {res_b.text}"
        org_b_id = res_b.json()["orgId"]
        print(f"✅ Organization B Provisioned: {org_b_id}")

        headers_a = {"Authorization": f"Bearer clerk_jwt_{clerk_id_a}"}
        headers_b = {"Authorization": f"Bearer clerk_jwt_{clerk_id_b}"}

        # 3. Create Agent A in Organization A
        res_agent_a = await client.post("http://localhost:8080/api/v1/agents",
            json={
                "name": "Receptionist Ria (Org A)",
                "purpose": "Receptionist",
                "language": "en-US",
                "voiceProvider": "deepgram",
                "voiceId": "aura-asteria-en",
                "greetingMessage": "Welcome to Organization A!"
            },
            headers=headers_a
        )
        assert res_agent_a.status_code == 200, f"Agent A Creation Failed: {res_agent_a.text}"
        agent_a_id = res_agent_a.json()["agent"]["id"]
        print(f"✅ Agent A Created in Org A: {agent_a_id}")

        # 4. Create Agent B in Organization B
        res_agent_b = await client.post("http://localhost:8080/api/v1/agents",
            json={
                "name": "Sales Specialist Alex (Org B)",
                "purpose": "Sales",
                "language": "en-US",
                "voiceProvider": "deepgram",
                "voiceId": "aura-orion-en",
                "greetingMessage": "Welcome to Organization B!"
            },
            headers=headers_b
        )
        assert res_agent_b.status_code == 200, f"Agent B Creation Failed: {res_agent_b.text}"
        agent_b_id = res_agent_b.json()["agent"]["id"]
        print(f"✅ Agent B Created in Org B: {agent_b_id}")

        # 5. Verify Isolation - Org A sees ONLY Agent A
        res_list_a = await client.get("http://localhost:8080/api/v1/agents", headers=headers_a)
        agents_a = res_list_a.json()["agents"]
        agent_ids_in_a = [ag["id"] for ag in agents_a]
        assert agent_a_id in agent_ids_in_a, "Org A missing Agent A!"
        assert agent_b_id not in agent_ids_in_a, "SECURITY VIOLATION: Org A can see Org B's agent!"
        print("✅ Org A agent list verified: Agent A present, Agent B isolated.")

        # 6. Verify Isolation - Org B sees ONLY Agent B
        res_list_b = await client.get("http://localhost:8080/api/v1/agents", headers=headers_b)
        agents_b = res_list_b.json()["agents"]
        agent_ids_in_b = [ag["id"] for ag in agents_b]
        assert agent_b_id in agent_ids_in_b, "Org B missing Agent B!"
        assert agent_a_id not in agent_ids_in_b, "SECURITY VIOLATION: Org B can see Org A's agent!"
        print("✅ Org B agent list verified: Agent B present, Agent A isolated.")

        # 7. CROSS-TENANT ATTACK VERIFICATION
        print("\n--- Verifying Cross-Tenant Direct API Attacks ---")

        # GET attack
        res_attack_get = await client.get(f"http://localhost:8080/api/v1/agents/{agent_b_id}", headers=headers_a)
        assert res_attack_get.status_code == 404, f"SECURITY FAIL: Org A GET Org B agent returned {res_attack_get.status_code}"
        print("✅ Cross-tenant GET attack blocked (404 Not Found).")

        # PATCH attack
        res_attack_patch = await client.patch(f"http://localhost:8080/api/v1/agents/{agent_b_id}", json={"name": "Hacked Name"}, headers=headers_a)
        assert res_attack_patch.status_code == 404, f"SECURITY FAIL: Org A PATCH Org B agent returned {res_attack_patch.status_code}"
        print("✅ Cross-tenant PATCH attack blocked (404 Not Found).")

        # DUPLICATE attack
        res_attack_dup = await client.post(f"http://localhost:8080/api/v1/agents/{agent_b_id}/duplicate", headers=headers_a)
        assert res_attack_dup.status_code == 404, f"SECURITY FAIL: Org A DUPLICATE Org B agent returned {res_attack_dup.status_code}"
        print("✅ Cross-tenant DUPLICATE attack blocked (404 Not Found).")

        # ACTIVATE attack
        res_attack_act = await client.post(f"http://localhost:8080/api/v1/agents/{agent_b_id}/activate", headers=headers_a)
        assert res_attack_act.status_code == 404, f"SECURITY FAIL: Org A ACTIVATE Org B agent returned {res_attack_act.status_code}"
        print("✅ Cross-tenant ACTIVATE attack blocked (404 Not Found).")

        # PAUSE attack
        res_attack_pause = await client.post(f"http://localhost:8080/api/v1/agents/{agent_b_id}/pause", headers=headers_a)
        assert res_attack_pause.status_code == 404, f"SECURITY FAIL: Org A PAUSE Org B agent returned {res_attack_pause.status_code}"
        print("✅ Cross-tenant PAUSE attack blocked (404 Not Found).")

        # TEST attack
        res_attack_test = await client.post(f"http://localhost:8080/api/v1/agents/{agent_b_id}/test", headers=headers_a)
        assert res_attack_test.status_code == 404, f"SECURITY FAIL: Org A TEST Org B agent returned {res_attack_test.status_code}"
        print("✅ Cross-tenant TEST attack blocked (404 Not Found).")

        # DELETE attack
        res_attack_del = await client.delete(f"http://localhost:8080/api/v1/agents/{agent_b_id}", headers=headers_a)
        assert res_attack_del.status_code == 404, f"SECURITY FAIL: Org A DELETE Org B agent returned {res_attack_del.status_code}"
        print("✅ Cross-tenant DELETE attack blocked (404 Not Found).")

        # 8. AGENT LIFECYCLE TESTS (Legitimate Owner Operations)
        print("\n--- Testing Agent Lifecycle Actions ---")

        # Activate Agent A
        res_act = await client.post(f"http://localhost:8080/api/v1/agents/{agent_a_id}/activate", headers=headers_a)
        assert res_act.status_code == 200 and res_act.json()["agent"]["status"] == "Active"
        print("✅ Agent A Activated successfully.")

        # Pause Agent A
        res_pause = await client.post(f"http://localhost:8080/api/v1/agents/{agent_a_id}/pause", headers=headers_a)
        assert res_pause.status_code == 200 and res_pause.json()["agent"]["status"] == "Paused"
        print("✅ Agent A Paused successfully.")

        # Test Agent A
        res_test = await client.post(f"http://localhost:8080/api/v1/agents/{agent_a_id}/test", headers=headers_a)
        assert res_test.status_code == 200 and "testSession" in res_test.json()
        print("✅ Agent A Test session initialized.")

        # Duplicate Agent A
        res_clone = await client.post(f"http://localhost:8080/api/v1/agents/{agent_a_id}/duplicate", headers=headers_a)
        assert res_clone.status_code == 200
        clone_id = res_clone.json()["agent"]["id"]
        print(f"✅ Agent A Duplicated: {clone_id}")

        # Delete Agent A
        res_del = await client.delete(f"http://localhost:8080/api/v1/agents/{agent_a_id}", headers=headers_a)
        assert res_del.status_code == 200
        print("✅ Agent A Deleted successfully.")

        print("\n==================================================")
        print("🎉 ALL MULTI-TENANT AGENT TESTS PASSED SUCCESSFULLY!")
        print("==================================================")

if __name__ == "__main__":
    asyncio.run(main())
