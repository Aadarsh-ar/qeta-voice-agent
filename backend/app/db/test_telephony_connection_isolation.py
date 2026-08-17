import asyncio
import httpx
import uuid
import jwt
import time

async def test_telephony_provider_isolation():
    print("\n=========================================================")
    print("🛡️ RUNNING TELEPHONY PROVIDER CONNECTION & MULTI-TENANT ISOLATION TESTS")
    print("=========================================================\n")

    clerk_a = f"user_clerk_a_{uuid.uuid4().hex[:6]}"
    clerk_b = f"user_clerk_b_{uuid.uuid4().hex[:6]}"

    # Mock JWT tokens
    jwt_a = jwt.encode({"sub": clerk_a, "exp": time.time() + 3600}, "secret_key_for_testing", algorithm="HS256")
    jwt_b = jwt.encode({"sub": clerk_b, "exp": time.time() + 3600}, "secret_key_for_testing", algorithm="HS256")

    headers_a = {"Authorization": f"Bearer {jwt_a}"}
    headers_b = {"Authorization": f"Bearer {jwt_b}"}

    async with httpx.AsyncClient(timeout=30.0) as client:
        # 1. Sync Clerk users
        res_sync_a = await client.post(
            "http://localhost:8080/api/v1/auth/clerk-sync",
            json={"clerkUserId": clerk_a, "email": f"{clerk_a}@qeta.in"},
            headers=headers_a
        )
        assert res_sync_a.status_code == 200
        org_a = res_sync_a.json()["orgId"]
        headers_a["X-Tenant-Id"] = org_a

        res_sync_b = await client.post(
            "http://localhost:8080/api/v1/auth/clerk-sync",
            json={"clerkUserId": clerk_b, "email": f"{clerk_b}@qeta.in"},
            headers=headers_b
        )
        assert res_sync_b.status_code == 200
        org_b = res_sync_b.json()["orgId"]
        headers_b["X-Tenant-Id"] = org_b

        print(f"✅ Users synced. Org A: {org_a}, Org B: {org_b}")

        # 2. Verify both start disconnected
        res_get_a = await client.get("http://localhost:8080/api/v1/telephony/provider", headers=headers_a)
        assert res_get_a.status_code == 200
        assert res_get_a.json()["connected"] is False

        res_get_b = await client.get("http://localhost:8080/api/v1/telephony/provider", headers=headers_b)
        assert res_get_b.status_code == 200
        assert res_get_b.json()["connected"] is False
        print("✅ Verified initial disconnected state for both tenants.")

        # 3. Connect Org A to Vobiz provider
        connect_payload = {
            "provider": "vobiz",
            "credentials": {
                "auth_id": "VBZ_ORG_A_ID",
                "auth_token": "VBZ_ORG_A_TOKEN",
                "sandbox_mode": True
            }
        }
        res_connect_a = await client.post(
            "http://localhost:8080/api/v1/telephony/provider/connect",
            json=connect_payload,
            headers=headers_a
        )
        assert res_connect_a.status_code == 200
        print("✅ Org A connected to Vobiz successfully (verified connection credentials).")

        # 4. Verify Org A can retrieve status with masked auth ID
        res_get_a = await client.get("http://localhost:8080/api/v1/telephony/provider", headers=headers_a)
        assert res_get_a.status_code == 200
        data_a = res_get_a.json()
        assert data_a["connected"] is True
        assert data_a["provider"] == "vobiz"
        assert data_a["credentials"]["auth_id"] == "VBZ••••"
        print(f"✅ Org A connection retrieved and verified. Masked Auth ID: {data_a['credentials']['auth_id']}")

        # 5. Verify Org B is completely isolated and STILL disconnected
        res_get_b = await client.get("http://localhost:8080/api/v1/telephony/provider", headers=headers_b)
        assert res_get_b.status_code == 200
        data_b = res_get_b.json()
        assert data_b["connected"] is False
        assert data_b["provider"] is None
        print("✅ Org B isolation verified. Org B remains disconnected.")

        # 6. Verify Org B cannot perform searches or provisioning (fails with not connected error)
        res_search_b = await client.get(
            "http://localhost:8080/api/v1/phone-numbers/available?country=IN",
            headers=headers_b
        )
        # Search numbers fails with 503 since provider is not connected
        assert res_search_b.status_code == 503
        assert res_search_b.json()["error"] == "TELEPHONY_NOT_CONFIGURED"
        print("✅ Verified Org B number search blocks successfully when disconnected.")

        # 7. Org A can perform searches successfully
        res_search_a = await client.get(
            "http://localhost:8080/api/v1/phone-numbers/available?country=IN",
            headers=headers_a
        )
        assert res_search_a.status_code == 200
        print("✅ Verified Org A number search succeeds successfully when connected.")

        # 8. Org A disconnects
        res_disconnect_a = await client.post(
            "http://localhost:8080/api/v1/telephony/provider/disconnect",
            headers=headers_a
        )
        assert res_disconnect_a.status_code == 200
        print("✅ Org A disconnected successfully.")

        # 9. Verify Org A is now disconnected
        res_get_a_final = await client.get("http://localhost:8080/api/v1/telephony/provider", headers=headers_a)
        assert res_get_a_final.json()["connected"] is False
        print("✅ Final verification: Org A successfully reverted to disconnected state.")

    print("\n=========================================================")
    print("🎉 ALL TELEPHONY CONNECTION & MULTI-TENANT ISOLATION TESTS PASSED 100%!")
    print("=========================================================\n")

if __name__ == "__main__":
    asyncio.run(test_telephony_provider_isolation())
