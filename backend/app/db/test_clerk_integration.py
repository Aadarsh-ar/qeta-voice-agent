import asyncio
import httpx
import uuid

async def main():
    print("Testing Enterprise Clerk IAM Migration & Multi-Tenant Isolation...")
    
    clerk_id_1 = f"user_clerk_test_{uuid.uuid4().hex[:6]}"
    email_1 = f"{clerk_id_1}@qeta.in"
    
    clerk_id_2 = f"user_clerk_test_{uuid.uuid4().hex[:6]}"
    email_2 = f"{clerk_id_2}@qeta.in"

    async with httpx.AsyncClient(timeout=30.0) as client:
        # 1. First-Time Clerk Login for User 1 (Provisioning Org & Owner Membership)
        token_1 = f"clerk_jwt_{clerk_id_1}_123"
        res_sync_1 = await client.post("http://localhost:8080/api/v1/auth/clerk-sync", 
            json={"clerkUserId": clerk_id_1, "email": email_1},
            headers={"Authorization": f"Bearer {token_1}"}
        )
        print(f"User 1 Sync (First Login): {res_sync_1.status_code} - {res_sync_1.json()}")
        assert res_sync_1.status_code == 200
        data_1 = res_sync_1.json()
        assert data_1["isFirstLogin"] == True
        assert data_1["user"]["clerkId"] == clerk_id_1
        org_id_1 = data_1["orgId"]

        # 2. Subsequent Clerk Login for User 1 (Finds Existing Organization)
        res_sync_1_repeat = await client.post("http://localhost:8080/api/v1/auth/clerk-sync", 
            json={"clerkUserId": clerk_id_1, "email": email_1},
            headers={"Authorization": f"Bearer {token_1}"}
        )
        print(f"User 1 Sync (Repeat Login): {res_sync_1_repeat.status_code} - {res_sync_1_repeat.json()}")
        assert res_sync_1_repeat.status_code == 200
        assert res_sync_1_repeat.json()["isFirstLogin"] == False
        assert res_sync_1_repeat.json()["orgId"] == org_id_1

        # 3. First-Time Clerk Login for User 2 (Separate Tenant Isolation Boundary)
        token_2 = f"clerk_jwt_{clerk_id_2}_456"
        res_sync_2 = await client.post("http://localhost:8080/api/v1/auth/clerk-sync", 
            json={"clerkUserId": clerk_id_2, "email": email_2},
            headers={"Authorization": f"Bearer {token_2}"}
        )
        print(f"User 2 Sync (First Login): {res_sync_2.status_code} - {res_sync_2.json()}")
        assert res_sync_2.status_code == 200
        data_2 = res_sync_2.json()
        org_id_2 = data_2["orgId"]
        assert org_id_1 != org_id_2, "Organizations must be isolated between distinct Clerk users!"

        # 4. Verify Tenant Resolution Middleware via Bearer Token
        res_calls_1 = await client.get("http://localhost:8080/api/calls", 
            headers={"Authorization": f"Bearer {token_1}"}
        )
        print(f"User 1 Calls Query (Isolated Tenant): {res_calls_1.status_code} - {res_calls_1.json()}")
        assert res_calls_1.status_code == 200

        print("\n🎉 CLERK IAM MIGRATION & TENANT ISOLATION VERIFIED SUCCESSFULLY!")

if __name__ == "__main__":
    asyncio.run(main())
