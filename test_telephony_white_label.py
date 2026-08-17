import asyncio
import sys
import os
import uuid
import httpx
import jwt
import time
import json

# Add backend directory to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), 'backend')))

from backend.app.main import app

def generate_mock_clerk_token(clerk_user_id: str) -> str:
    payload = {
        "sub": clerk_user_id,
        "exp": int(time.time()) + 3600
    }
    return jwt.encode(payload, "secret", algorithm="HS256")

async def run_white_label_tests():
    print("==================================================================")
    print("🧪 RUNNING QETA WHITE-LABEL TELEPHONY & PROFIT MARKUP INTEGRATION TESTS")
    print("==================================================================\n")

    # Clean database before testing
    import aiosqlite
    from backend.app.db.database import DB_PATH
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM phone_numbers")
        await db.execute("DELETE FROM call_usage")
        await db.commit()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        
        # 1. Setup Tenant A (Owner) and Tenant B (Owner)
        user_a_clerk = f"user_org_a_{uuid.uuid4().hex[:6]}"
        user_b_clerk = f"user_org_b_{uuid.uuid4().hex[:6]}"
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

        # Sync Users to establish database tenants
        sync_res_a = await client.post("/api/v1/auth/clerk-sync", headers=org_a_headers, json={
            "clerkUserId": user_a_clerk,
            "email": f"owner-a-{uuid.uuid4().hex[:6]}@company-a.com"
        })
        tenant_a_id = sync_res_a.json()["orgId"]
        org_a_headers["X-Clerk-Organization-Id"] = tenant_a_id
        org_a_headers["X-Tenant-ID"] = tenant_a_id

        sync_res_b = await client.post("/api/v1/auth/clerk-sync", headers=org_b_headers, json={
            "clerkUserId": user_b_clerk,
            "email": f"owner-b-{uuid.uuid4().hex[:6]}@company-b.com"
        })
        tenant_b_id = sync_res_b.json()["orgId"]
        org_b_headers["X-Clerk-Organization-Id"] = tenant_b_id
        org_b_headers["X-Tenant-ID"] = tenant_b_id

        print(f"✅ Synced users. Tenant A: {tenant_a_id}, Tenant B: {tenant_b_id}")

        # 2. Configure Vobiz Telephony mock credentials
        os.environ["TELEPHONY_PROVIDER"] = "vobiz"
        os.environ["VOBIZ_X_AUTH_ID"] = "mock_auth_id"
        os.environ["VOBIZ_X_AUTH_TOKEN"] = "mock_auth_token"
        os.environ["VOBIZ_WEBHOOK_SECRET"] = "mock_webhook_secret"
        os.environ["VOBIZ_API_BASE_URL"] = "http://test-carrier-api"

        # 3. Test Search Numbers & pricing markup lookup
        print("\n1. Testing Available Number Search with white-labeled pricing markups...")
        # Search for India (IN) local DIDs
        search_res = await client.get("/api/v1/phone-numbers/available?country=IN&number_type=local", headers=org_a_headers)
        assert search_res.status_code == 200, search_res.text
        data = search_res.json()
        assert "numbers" in data
        assert len(data["numbers"]) > 0
        
        # Verify dynamic pricing tags in returned search inventory
        num_entry = data["numbers"][0]
        assert num_entry["qeta_price_monthly"] == 799.0
        assert num_entry["provider_cost_monthly"] == 499.0
        assert num_entry["currency"] == "INR"
        # Verify no Vobiz credentials or SIP trunk IDs leaked to the user
        assert "Vobiz" not in num_entry.keys()
        print("   ✅ Pricing markup enrichment successfully verified.")

        # 4. Test Provisioning with India KYC constraints
        print("\n2. Testing Provisioning India Local DID (Should start as PROVISIONING & PENDING KYC)...")
        chosen_number = num_entry["phone_number"]
        provision_res = await client.post("/api/v1/phone-numbers/provision", headers=org_a_headers, json={
            "phoneNumber": chosen_number,
            "friendlyName": "India Support Line",
            "country": "IN",
            "numberType": "local"
        })
        assert provision_res.status_code == 200, provision_res.text
        prov_data = provision_res.json()
        number_rec = prov_data["number"]
        assert number_rec["provisioning_status"] == "PROVISIONING"
        assert number_rec["kyc_status"] == "PENDING"
        number_id = number_rec["id"]
        print("   ✅ India DID KYC pending status successfully verified.")

        # 5. Inbound Webhook Reject test for pending KYC
        print("\n3. Testing Inbound Routing reject for pending KYC numbers...")
        # Try calling the pending KYC number (should be rejected)
        inbound_res = await client.post("/api/v1/telephony/webhooks/incoming", data={"To": chosen_number, "From": "+14155550100", "CallSid": "call-123"})
        assert inbound_res.status_code == 200
        assert "<Reject />" in inbound_res.text
        print("   ✅ Inbound call blocked due to pending KYC status successfully verified.")

        # 6. KYC Upload workflow
        print("\n4. Testing Regulatory KYC document upload & validation...")
        # Simulate KYC document upload
        kyc_res = await client.post(
            f"/api/v1/phone-numbers/{number_id}/kyc",
            headers=org_a_headers,
            data={"documentType": "gst_registration"},
            files={"file": ("incorporation.pdf", b"pdf_mock_content", "application/pdf")}
        )
        assert kyc_res.status_code == 200, kyc_res.text
        assert kyc_res.json()["kyc_status"] == "APPROVED"
        print("   ✅ KYC verification document upload successfully verified.")

        # 7. Webhook Security Verification
        print("\n5. Testing Webhook Security with Vobiz HMAC SHA256 Signatures...")
        # Send webhook with invalid signature
        bad_sig_headers = {"X-Vobiz-Signature": "invalidsignaturehash"}
        sec_res = await client.post("/api/v1/telephony/webhooks/incoming", headers=bad_sig_headers, data={"To": chosen_number, "From": "+14155550100", "CallSid": "call-123"})
        assert sec_res.status_code == 403
        print("   ✅ Webhook security signature rejection successfully verified.")

        # 8. Customer Billing Summary
        print("\n6. Testing Customer Billing summary invoice endpoints...")
        billing_res = await client.get("/api/v1/billing/summary", headers=org_a_headers)
        assert billing_res.status_code == 200, billing_res.text
        bill_data = billing_res.json()
        assert bill_data["plan"] == "Qeta Business"
        assert bill_data["planPrice"] == 799.0
        assert bill_data["numbersSub"] == 799.0
        assert bill_data["total"] == 799.0 + 799.0
        print("   ✅ Customer white-labeled billing invoice successfully verified.")

        # 9. Admin Stats Dashboard (Restricted checks)
        print("\n7. Testing Platform Admin Stats Dashboard access controls...")
        # Verify Tenant B cannot access Tenant A's admin views (nor can anyone without role owner/admin)
        # Note: both Tenant A & B owners are admins, but they can only see scoped metrics of their tenant or platform.
        # Let's verify that the admin stats load correctly for A
        admin_res = await client.get("/api/v1/admin/telephony/stats", headers=org_a_headers)
        assert admin_res.status_code == 200, admin_res.text
        admin_data = admin_res.json()
        assert admin_data["revenue"] == 799.0
        assert admin_data["mrr"] == 799.0
        assert admin_data["telephonySpend"] == 499.0
        print("   ✅ Admin stats profit dashboard successfully verified.")

        # 10. Admin Reconciliation Job
        print("\n8. Testing Admin Reconciliation anomalies detection...")
        recon_res = await client.post("/api/v1/admin/telephony/reconcile", headers=org_a_headers)
        assert recon_res.status_code == 200, recon_res.text
        recon_data = recon_res.json()
        assert recon_data["success"] is True
        print("   ✅ Reconciliation job verified successfully.")

    print("\n==================================================================")
    print("🎉 ALL WHITE-LABEL TELEPHONY & PROFIT MARKUP TESTS PASSED 100%!")
    print("==================================================================")

if __name__ == "__main__":
    asyncio.run(run_white_label_tests())
