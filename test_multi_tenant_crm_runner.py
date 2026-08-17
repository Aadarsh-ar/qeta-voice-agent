import asyncio
import httpx
import uuid

async def main():
    print("==================================================")
    print("TESTING PHASE 5 — ENTERPRISE CRM & LEAD PIPELINE ENGINE")
    print("==================================================")

    user_a = f"user_crm_a_{uuid.uuid4().hex[:6]}"
    user_b = f"user_crm_b_{uuid.uuid4().hex[:6]}"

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

        # 2. Create CRM Profile for Org A
        print("\n2. Creating CRM Profile for Org A...")
        phone = "+919391536082"
        res_create = await client.post("http://localhost:8080/api/v1/crm/profiles",
            json={
                "phoneNumber": phone,
                "fullName": "Eswar Gummagatta",
                "email": "eswar@acme.com",
                "companyName": "Acme Technologies",
                "stage": "lead",
                "leadScore": 25,
                "memorySummary": "Interested in enterprise AI voice agents for inbound support."
            },
            headers=headers_a
        )
        assert res_create.status_code == 200, f"Create CRM profile failed: {res_create.text}"
        profile_a = res_create.json()["profile"]
        pid_a = profile_a["id"]
        print(f"✅ Org A CRM Profile Created: ID={pid_a}, Stage={profile_a['stage']}, Score={profile_a['lead_score']}")

        # 3. Update Pipeline Stage to Demo Scheduled
        print("\n3. Moving Prospect to 'Demo Scheduled' Pipeline Stage...")
        res_stage = await client.patch(f"http://localhost:8080/api/v1/crm/profiles/{pid_a}/stage",
            json={"stage": "demo_scheduled"},
            headers=headers_a
        )
        assert res_stage.status_code == 200, f"Stage update failed: {res_stage.text}"
        print(f"✅ Stage updated: {res_stage.json()['profile']['stage']}")

        # 4. Add Internal Team Note & Inspect Activity Log
        print("\n4. Adding Internal Team Note to CRM Profile...")
        res_note = await client.post(f"http://localhost:8080/api/v1/crm/profiles/{pid_a}/notes",
            json={"note": "Confirmed demo call scheduled for Thursday 2 PM IST."},
            headers=headers_a
        )
        assert res_note.status_code == 200, f"Note addition failed: {res_note.text}"

        res_details = await client.get(f"http://localhost:8080/api/v1/crm/profiles/{pid_a}", headers=headers_a)
        assert res_details.status_code == 200, f"Details failed: {res_details.text}"
        activities = res_details.json()["activities"]
        print(f"✅ Logged Activities Count: {len(activities)} (Latest: {activities[0]['title']})")

        # 5. Verify Cross-Tenant Isolation Attacks
        print("\n5. Verifying Cross-Tenant Security Isolation Attacks...")
        res_attack_get = await client.get(f"http://localhost:8080/api/v1/crm/profiles/{pid_a}", headers=headers_b)
        assert res_attack_get.status_code == 404, f"Security Breach! Org B accessed Org A profile: {res_attack_get.text}"
        print("✅ Security Attack Blocked: Org B GET Org A CRM profile -> 404 Not Found.")

        res_attack_del = await client.delete(f"http://localhost:8080/api/v1/crm/profiles/{pid_a}", headers=headers_b)
        assert res_attack_del.status_code == 404, f"Security Breach! Org B deleted Org A CRM profile: {res_attack_del.text}"
        print("✅ Security Attack Blocked: Org B DELETE Org A CRM profile -> 404 Not Found.")

        print("\n==================================================")
        print("🎉 ALL PHASE 5 ENTERPRISE CRM ENGINE TESTS PASSED!")
        print("==================================================")

if __name__ == "__main__":
    asyncio.run(main())
