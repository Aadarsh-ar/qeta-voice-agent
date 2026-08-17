import asyncio
import httpx
import uuid

async def main():
    print("==================================================")
    print("TESTING PHASE 4 — BULK AI CAMPAIGN & DISPATCH ENGINE")
    print("==================================================")

    import jwt
    
    user_a = f"user_cmp_a_{uuid.uuid4().hex[:6]}"
    user_b = f"user_cmp_b_{uuid.uuid4().hex[:6]}"
    
    token_a = jwt.encode({"sub": user_a}, "secret", algorithm="HS256")
    token_b = jwt.encode({"sub": user_b}, "secret", algorithm="HS256")

    async with httpx.AsyncClient(timeout=30.0) as client:
        # 1. Provision Org A and Org B
        print("\n1. Provisioning Tenant Organizations...")
        res_a = await client.post("http://localhost:8080/api/v1/auth/clerk-sync",
            json={"clerkUserId": user_a, "email": f"{user_a}@qeta.in"},
            headers={"Authorization": f"Bearer {token_a}"}
        )
        assert res_a.status_code == 200, f"Sync A failed: {res_a.text}"
        org_a = res_a.json()["orgId"]
        headers_a = {"Authorization": f"Bearer {token_a}"}

        res_b = await client.post("http://localhost:8080/api/v1/auth/clerk-sync",
            json={"clerkUserId": user_b, "email": f"{user_b}@qeta.in"},
            headers={"Authorization": f"Bearer {token_b}"}
        )
        assert res_b.status_code == 200, f"Sync B failed: {res_b.text}"
        org_b = res_b.json()["orgId"]
        headers_b = {"Authorization": f"Bearer {token_b}"}

        print(f"✅ Org A Provisioned: {org_a}")
        print(f"✅ Org B Provisioned: {org_b}")

        # 2. Create Campaign for Org A
        print("\n2. Creating Campaign for Org A...")
        res_cmp_a = await client.post("http://localhost:8080/api/v1/campaigns",
            json={
                "name": "Q3 Enterprise Renewal Campaign",
                "agentId": "default_agent",
                "concurrencyLimit": 3,
                "maxRetries": 2
            },
            headers=headers_a
        )
        assert res_cmp_a.status_code == 200, f"Create campaign A failed: {res_cmp_a.text}"
        cmp_a = res_cmp_a.json()["campaign"]
        cmp_id_a = cmp_a["id"]
        print(f"✅ Org A Campaign Created: ID={cmp_id_a}, Status={cmp_a['status']}")

        # 3. Bulk Upload Leads for Org A Campaign
        print("\n3. Bulk Uploading Leads for Org A Campaign...")
        leads_data = [
            {"name": "Alice Smith", "phoneNumber": "+919391536082", "customVariables": {"plan": "Enterprise"}},
            {"name": "Bob Jones", "phoneNumber": "+919110339194", "customVariables": {"plan": "Pro"}},
            {"name": "Charlie Brown", "phoneNumber": "+916305367443", "customVariables": {"plan": "Starter"}}
        ]
        res_upload = await client.post(f"http://localhost:8080/api/v1/campaigns/{cmp_id_a}/leads/upload",
            json={"leads": leads_data},
            headers=headers_a
        )
        assert res_upload.status_code == 200, f"Lead upload failed: {res_upload.text}"
        print(f"✅ Uploaded {res_upload.json()['insertedCount']} leads to Org A Campaign.")

        # 4. Launch Asynchronous Dispatcher for Org A Campaign
        print("\n4. Starting Asynchronous Campaign Dispatcher for Org A...")
        res_start = await client.post(f"http://localhost:8080/api/v1/campaigns/{cmp_id_a}/start", headers=headers_a)
        assert res_start.status_code == 200, f"Start failed: {res_start.text}"
        print(f"✅ Campaign Dispatcher Started! Message: {res_start.json()['message']}")

        # 5. Poll Dispatcher Execution Progress
        print("\n5. Polling Campaign Dispatch Progress...")
        for attempt in range(8):
            await asyncio.sleep(1.0)
            res_inspect = await client.get(f"http://localhost:8080/api/v1/campaigns/{cmp_id_a}", headers=headers_a)
            cmp_info = res_inspect.json()["campaign"]
            print(f"   [Attempt {attempt+1}] Status: {cmp_info['status']} | Completed: {cmp_info['completed_leads']}/{cmp_info['total_leads']} (Successful: {cmp_info['successful_calls']}, Failed: {cmp_info['failed_calls']})")
            if cmp_info["status"] == "completed" or cmp_info["completed_leads"] >= cmp_info["total_leads"]:
                print(f"✅ Campaign Dispatch Reached Completion State!")
                break

        # 6. Verify Cross-Tenant Isolation Attacks
        print("\n6. Verifying Cross-Tenant Campaign Isolation Security Attacks...")
        res_attack_get = await client.get(f"http://localhost:8080/api/v1/campaigns/{cmp_id_a}", headers=headers_b)
        assert res_attack_get.status_code == 404, f"Security Breach! Org B accessed Org A campaign: {res_attack_get.text}"
        print("✅ Security Attack Blocked: Org B GET Org A campaign -> 404 Not Found.")

        res_attack_del = await client.delete(f"http://localhost:8080/api/v1/campaigns/{cmp_id_a}", headers=headers_b)
        assert res_attack_del.status_code == 404, f"Security Breach! Org B deleted Org A campaign: {res_attack_del.text}"
        print("✅ Security Attack Blocked: Org B DELETE Org A campaign -> 404 Not Found.")

        print("\n==================================================")
        print("🎉 ALL PHASE 4 BULK AI CAMPAIGN ENGINE TESTS PASSED!")
        print("==================================================")

if __name__ == "__main__":
    asyncio.run(main())
