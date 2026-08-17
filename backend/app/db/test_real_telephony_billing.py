import asyncio
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")))
import httpx
import uuid
import jwt
import time


async def test_real_telephony_billing_integration():
    print("Testing Real Vobiz Telephony & eKYC Webhook integration with valid JWT...")
    
    clerk_id = f"user_clerk_{uuid.uuid4().hex[:6]}"
    email = f"{clerk_id}@qeta.in"
    
    # 1. Generate a valid mock JWT token for Clerk authentication
    token_payload = {
        "sub": clerk_id,
        "exp": time.time() + 3600
    }
    jwt_token = jwt.encode(token_payload, "secret_key_for_testing", algorithm="HS256")
    headers = {
        "Authorization": f"Bearer {jwt_token}"
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        # 2. Sync Clerk user & provision organization
        res_sync = await client.post(
            "http://localhost:8080/api/v1/auth/clerk-sync", 
            json={"clerkUserId": clerk_id, "email": email},
            headers=headers
        )
        print(f"2. Clerk Sync Response: {res_sync.status_code}")
        assert res_sync.status_code == 200, f"Sync failed: {res_sync.text}"
        sync_data = res_sync.json()
        org_id = sync_data["orgId"]
        print(f"   Provisioned organization: {org_id}")

        # Add Organization Header context for tenant resolution
        headers["X-Tenant-Id"] = org_id

        # Seed provider connection for the dynamic tenant ID
        from backend.app.core.security import encrypt_data
        from backend.app.db.database import DB_PATH
        import aiosqlite
        import json
        test_creds = json.dumps({"auth_id": "mock_auth_id", "auth_token": "mock_auth_token", "sandbox_mode": True})
        enc_creds = encrypt_data(test_creds)
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                """INSERT OR REPLACE INTO telephony_provider_connections 
                   (id, organization_id, provider, status, encrypted_credentials)
                   VALUES (?, ?, 'vobiz', 'connected', ?)""",
                (f"conn_{str(org_id)[:8]}", str(org_id), enc_creds)
            )

            await db.commit()


        # 3. Test Available Numbers Search (Sandbox paginated mode)
        available_url = "http://localhost:8080/api/v1/phone-numbers/available"
        res_search = await client.get(
            available_url, 
            params={"country": "IN", "page": 1, "page_size": 10}, 
            headers=headers
        )
        print(f"3. Available Numbers Response: {res_search.status_code}")
        assert res_search.status_code == 200, f"Available search failed: {res_search.text}"
        search_data = res_search.json()
        assert search_data["success"] is True
        assert "numbers" in search_data
        assert len(search_data["numbers"]) > 0
        assert search_data["page"] == 1
        print(f"   First number returned: {search_data['numbers'][0]['phone_number']} (Qeta Price: ₹{search_data['numbers'][0]['monthly_price']})")

        # 4. Test eKYC Redirect Session Initiation
        kyc_start_url = "http://localhost:8080/api/v1/kyc/start-session"
        kyc_payload = {
            "business_name": "Qeta Test Business",
            "business_type": "private_limited",
            "country": "IN",
            "email": "test@qeta.co",
            "redirect_url": "https://dashboard.qeta.co/telephony"
        }
        res_kyc = await client.post(kyc_start_url, json=kyc_payload, headers=headers)
        print(f"4. eKYC Session Start Response: {res_kyc.status_code}")
        assert res_kyc.status_code == 200, f"eKYC session initiation failed: {res_kyc.text}"
        kyc_data = res_kyc.json()
        assert kyc_data["success"] is True
        assert "widget_url" in kyc_data
        assert "kyc_reference_id" in kyc_data
        print(f"   Vobiz Session reference ID: {kyc_data['kyc_reference_id']}")
        print(f"   Vobiz widget redirect URL: {kyc_data['widget_url']}")

        # 5. Test Webhook Event processing (verified state transition)
        webhook_url = "http://localhost:8080/api/v1/telephony/webhooks/kyc"
        webhook_payload = {
            "session_id": kyc_data["kyc_reference_id"],
            "account_auth_id": "SA_MOCK_SUB",
            "status": "verified",
            "verified_data": {
                "business_name": "Qeta Test Business",
                "business_type": "private_limited"
            }
        }
        res_webhook = await client.post(webhook_url, json=webhook_payload)
        print(f"5. Webhook Response: {res_webhook.status_code} - {res_webhook.json()}")
        assert res_webhook.status_code == 200, f"Webhook failed: {res_webhook.text}"
        assert res_webhook.json()["success"] is True

        # 6. Verify Local Org KYC status is now VERIFIED
        status_url = "http://localhost:8080/api/v1/kyc"
        res_status = await client.get(status_url, headers=headers)
        print(f"6. KYC Org Status after Webhook: {res_status.status_code}")
        assert res_status.status_code == 200, f"Get status failed: {res_status.text}"
        status_data = res_status.json()
        assert status_data["kyc"]["status"] == "VERIFIED"
        print(f"   Updated Org Status: {status_data['kyc']['status']} (verified_at = {status_data['kyc']['verified_at']})")

        print("\n🎉 ALL REAL VOBIZ TELEPHONY + eKYC WEBHOOK TESTS PASSED SUCCESSFULLY!")

if __name__ == '__main__':
    asyncio.run(test_real_telephony_billing_integration())
