import asyncio
import httpx
import uuid

async def main():
    print("==================================================")
    print("TESTING PHASE 6 — TELEPHONY & SIP TRUNKING ENGINE")
    print("==================================================")

    user_a = f"user_tel_a_{uuid.uuid4().hex[:6]}"
    user_b = f"user_tel_b_{uuid.uuid4().hex[:6]}"

    async with httpx.AsyncClient(timeout=30.0) as client:
        # 1. Provision Org A and Org B
        print("\n1. Provisioning Tenant Organizations...")
        res_a = await client.post("http://localhost:8080/api/v1/auth/clerk-sync",
            json={"clerkUserId": user_a, "email": f"{user_a}@qeta.in"},
            headers={"Authorization": f"Bearer clerk_jwt_{user_a}"}
        )
        assert res_a.status_code == 200, f"Sync A failed: {res_a.text}"
        org_a = res_a.json()["orgId"]
        headers_a = {"Authorization": f"Bearer clerk_jwt_{user_a}"}

        res_b = await client.post("http://localhost:8080/api/v1/auth/clerk-sync",
            json={"clerkUserId": user_b, "email": f"{user_b}@qeta.in"},
            headers={"Authorization": f"Bearer clerk_jwt_{user_b}"}
        )
        assert res_b.status_code == 200, f"Sync B failed: {res_b.text}"
        org_b = res_b.json()["orgId"]
        headers_b = {"Authorization": f"Bearer clerk_jwt_{user_b}"}

        print(f"✅ Org A Provisioned: {org_a}")
        print(f"✅ Org B Provisioned: {org_b}")

        # 2. Rent DID Phone Number for Org A
        print("\n2. Renting DID Phone Number for Org A...")
        phone_num = f"+1415{uuid.uuid4().hex[:7]}"
        res_rent = await client.post("http://localhost:8080/api/v1/telephony/numbers/rent",
            json={
                "phoneNumber": phone_num,
                "friendlyName": "Main Sales Hotline",
                "provider": "twilio"
            },
            headers=headers_a
        )
        assert res_rent.status_code == 200, f"Rent number failed: {res_rent.text}"
        num_a = res_rent.json()["number"]
        num_id_a = num_a["id"]
        print(f"✅ Org A DID Number Provisioned: ID={num_id_a}, Phone={num_a['phone_number']}")

        # 3. Assign Number to AI Agent
        print("\n3. Binding Phone Number to AI Agent...")
        res_assign = await client.post("http://localhost:8080/api/v1/telephony/numbers/assign",
            json={"phoneId": num_id_a, "agentId": "default_agent"},
            headers=headers_a
        )
        assert res_assign.status_code == 200, f"Assign failed: {res_assign.text}"
        print(f"✅ Bound number {num_id_a} to default_agent")

        # 4. Register BYO-Carrier SIP Trunk
        print("\n4. Registering BYO Enterprise SIP Trunk for Org A...")
        res_sip = await client.post("http://localhost:8080/api/v1/telephony/sip-trunks",
            json={
                "name": "Cisco Enterprise PBX",
                "outboundAddress": "sip.acme.com:5060",
                "username": "cisco_admin",
                "authRealm": "acme.com"
            },
            headers=headers_a
        )
        assert res_sip.status_code == 200, f"SIP Trunk creation failed: {res_sip.text}"
        trunk_a = res_sip.json()["trunk"]
        print(f"✅ SIP Trunk Registered: ID={trunk_a['id']}, Host={trunk_a['outbound_address']}")

        # 5. Verify Cross-Tenant Security Attacks
        print("\n5. Verifying Cross-Tenant Telephony Security Isolation Attacks...")
        res_attack_list = await client.get("http://localhost:8080/api/v1/telephony/numbers", headers=headers_b)
        assert res_attack_list.status_code == 200
        org_b_numbers = res_attack_list.json()["numbers"]
        assert len(org_b_numbers) == 0, f"Security Breach! Org B can see Org A numbers: {org_b_numbers}"
        print("✅ Security Attack Blocked: Org B listed numbers -> 0 numbers returned.")

        res_attack_del = await client.delete(f"http://localhost:8080/api/v1/telephony/numbers/{num_id_a}", headers=headers_b)
        assert res_attack_del.status_code == 404, f"Security Breach! Org B deleted Org A phone number: {res_attack_del.text}"
        print("✅ Security Attack Blocked: Org B DELETE Org A phone number -> 404 Not Found.")

        print("\n==================================================")
        print("🎉 ALL PHASE 6 TELEPHONY ENGINE TESTS PASSED!")
        print("==================================================")

if __name__ == "__main__":
    asyncio.run(main())
