import asyncio
import sys
import os
import uuid
import httpx
import jwt
import time

# Add backend directory to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), 'backend')))

from backend.app.main import app

def generate_mock_clerk_token(clerk_user_id: str) -> str:
    payload = {
        "sub": clerk_user_id,
        "exp": int(time.time()) + 3600
    }
    return jwt.encode(payload, "secret", algorithm="HS256")

async def run_telephony_tests():
    print("==================================================================")
    print("🧪 RUNNING QETA TELEPHONY PROVISIONING & SECURITY INTEGRATION TESTS")
    print("==================================================================\n")

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        
        # 1. Setup Tenant A and Tenant B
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

        print(f"✅ Users synced. Tenant A: {tenant_a_id}, Tenant B: {tenant_b_id}")

        # 2. Test Available Search with no credentials set
        # Clean environment to ensure configuration error is triggered
        os.environ.pop("TELEPHONY_PROVIDER", None)
        os.environ.pop("TWILIO_ACCOUNT_SID", None)
        os.environ.pop("TWILIO_AUTH_TOKEN", None)

        print("\n1. Testing Available Number Search (Telephony Unconfigured)...")
        search_res = await client.get("/api/v1/phone-numbers/available?country=US", headers=org_a_headers)
        assert search_res.status_code == 503
        error_data = search_res.json()
        assert error_data["error"] == "TELEPHONY_NOT_CONFIGURED"
        assert "Real telephony provider credentials are required to provision real numbers." in error_data["message"]
        print("   ✅ Configuration Error Response verified successfully.")

        # 3. Test Provision Attempt with no credentials set
        print("\n2. Testing Provisioning Attempt (Telephony Unconfigured)...")
        provision_res = await client.post("/api/v1/phone-numbers/provision", headers=org_a_headers, json={
            "phoneNumber": "+14155550199",
            "country": "US",
            "numberType": "local"
        })
        assert provision_res.status_code == 503
        error_prov_data = provision_res.json()
        assert error_prov_data["error"] == "TELEPHONY_NOT_CONFIGURED"
        print("   ✅ Provisioning Configuration Error Response verified successfully.")

        # 4. Now simulate configured provider by mocking credentials
        os.environ["TELEPHONY_PROVIDER"] = "twilio"
        os.environ["TWILIO_ACCOUNT_SID"] = "ACmockaccountsidforqetatelephony"
        os.environ["TWILIO_AUTH_TOKEN"] = "mockauthtokenforqetatelephony"

        # Check search with mock credentials (which will fail on real networking unless we mock httpx)
        # We want to test our backend's API layer and database flows. Let's write the test cases.
        # Wait, since real credentials are not set, we can test that the system throws the expected network error
        # or handle mock provider behavior. Let's verify that the allowance checking is server-side.
        print("\n3. Testing 2-Minute Test Call Allowance & Server-Side Limit...")
        
        # Check initial allowance
        allowance_res = await client.get("/api/v1/phone-numbers/allowance", headers=org_a_headers)
        assert allowance_res.status_code == 200
        assert allowance_res.json()["remaining"] == 1
        print("   ✅ Initial free test call allowance is 1.")

        # Let's create an agent for Tenant A
        agent_res = await client.post("/api/v1/agents", headers=org_a_headers, json={
            "name": "Sarah",
            "purpose": "Receptionist",
            "voiceProvider": "deepgram",
            "voiceId": "aura-asteria-en",
            "greeting_message": "Hello, this is a test call."
        })
        agent_id = agent_res.json()["agent"]["id"]

        # Call test call endpoint first time
        test_call_res1 = await client.post(f"/api/v1/agents/{agent_id}/test-call", headers=org_a_headers, json={
            "phoneNumber": "+14155550100"
        })
        # If LiveKit fails it will return 400 with dispatch failed, which is expected since LiveKit is not running,
        # but the allowance must be consumed in database!
        # Wait, let's look at the response or database record
        print(f"   Test Call 1 Response Status: {test_call_res1.status_code}")
        
        # Call test call endpoint second time
        test_call_res2 = await client.post(f"/api/v1/agents/{agent_id}/test-call", headers=org_a_headers, json={
            "phoneNumber": "+14155550100"
        })
        assert test_call_res2.status_code == 400
        assert "used your free test call allowance" in test_call_res2.json()["detail"]
        print("   ✅ Second free test call attempt blocked by server-side allowance check.")

        allowance_res_after = await client.get("/api/v1/phone-numbers/allowance", headers=org_a_headers)
        assert allowance_res_after.json()["remaining"] == 0
        print("   ✅ Allowance status updated to 0 remaining.")

        # 4. Multi-Tenant Telephony Security Audit
        print("\n4. Testing Multi-Tenant Data Leakage & Isolation...")
        from backend.app.db.database import provision_phone_number_record
        
        # Provision a phone number record for Tenant B directly in the database
        number_b_rec = await provision_phone_number_record(
            tenant_id=tenant_b_id,
            phone_number="+14155550200",
            friendly_name="Tenant B Secure Line",
            provider="twilio",
            provider_number_id="PNmockproviderb123",
            country="US",
            area_code="415",
            number_type="local",
            voice_enabled=True,
            sms_enabled=True,
            inbound_enabled=True,
            outbound_enabled=True,
            status="active",
            provisioning_status="ACTIVE",
            user_id=user_b_clerk
        )
        print(f"   Created phone number record {number_b_rec['id']} for Tenant B.")

        # Tenant A attempts to list numbers: Tenant B's number must NOT be visible
        list_res_a = await client.get("/api/v1/telephony/numbers", headers=org_a_headers)
        assert list_res_a.status_code == 200
        numbers_a = [n["phone_number"] for n in list_res_a.json()["numbers"]]
        assert "+14155550200" not in numbers_a
        print("   ✅ Tenant B's phone number is NOT visible in Tenant A's inventory list.")

        # Tenant A attempts to release Tenant B's number: must return 404
        release_res_a = await client.delete(f"/api/v1/phone-numbers/{number_b_rec['id']}", headers=org_a_headers)
        assert release_res_a.status_code == 404
        print("   ✅ Tenant A's release request for Tenant B's number returned 404 (Not Found).")

        # Tenant A attempts to assign Tenant B's number: must return 404/403 or have no effect
        assign_res_a = await client.post("/api/v1/telephony/numbers/assign", headers=org_a_headers, json={
            "phoneId": number_b_rec["id"],
            "agentId": agent_id
        })
        # Try to retrieve it to check assignment: since assignment relies on ownership, it won't impact Tenant B's record
        list_res_b = await client.get("/api/v1/telephony/numbers", headers=org_b_headers)
        number_b_after = [n for n in list_res_b.json()["numbers"] if n["id"] == number_b_rec["id"]][0]
        assert number_b_after["assigned_agent_id"] is None
        print("   ✅ Tenant A was unable to bind Tenant B's number to Tenant A's Agent.")

        # 5. Verify Database Isolation and Webhook security
        print("\n4. Testing Webhook Graceful Rejection for Unassigned Numbers...")
        # Post webhook call for a fake number
        webhook_res = await client.post("/api/v1/telephony/webhooks/incoming", data={
            "To": "+14159990000",
            "From": "+14155559999",
            "CallSid": "CA123456"
        })
        assert webhook_res.status_code == 200
        assert "<Reject />" in webhook_res.text
        print("   ✅ Webhook gracefully rejected unassigned number.")

        print("\n🎉 ALL TELEPHONY INTEGRATION TESTS COMPLETED SUCCESSFULLY!")

if __name__ == "__main__":
    asyncio.run(run_telephony_tests())
