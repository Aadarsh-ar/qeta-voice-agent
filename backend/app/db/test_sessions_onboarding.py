import asyncio
import httpx
import uuid

async def main():
    print("Testing Enterprise Session Management & Onboarding APIs...")
    
    # 1. Register a test user
    email = f"session_test_{uuid.uuid4().hex[:6]}@example.com"
    async with httpx.AsyncClient() as client:
        # Register user
        res_reg = await client.post("http://localhost:8080/api/v1/auth/register", json={
            "email": email,
            "password": "SuperSecretPassword123!",
            "role": "owner",
            "tenantId": "test-tenant-123"
        })
        print(f"Register: {res_reg.status_code} - {res_reg.json()}")
        assert res_reg.status_code == 200

        # Login to generate token and track session
        res_login = await client.post("http://localhost:8080/api/v1/auth/login", json={
            "email": email,
            "password": "SuperSecretPassword123!"
        })
        print(f"Login: {res_login.status_code} - {res_login.json()}")
        assert res_login.status_code == 200
        
        data = res_login.json()
        token = data["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        
        # 2. Get active sessions
        res_sess = await client.get("http://localhost:8080/api/v1/auth/sessions", headers=headers)
        print(f"Get Sessions: {res_sess.status_code} - {res_sess.json()}")
        assert res_sess.status_code == 200
        sessions = res_sess.json()["sessions"]
        assert len(sessions) > 0, "No active sessions tracked!"
        
        # 3. Revoke specific session
        sess_id = sessions[0]["id"]
        res_rev = await client.post("http://localhost:8080/api/v1/auth/sessions/revoke", json={
            "sessionId": sess_id
        }, headers=headers)
        print(f"Revoke specific session: {res_rev.status_code} - {res_rev.json()}")
        assert res_rev.status_code == 200
        
        # Verify it is no longer active
        res_sess2 = await client.get("http://localhost:8080/api/v1/auth/sessions", headers=headers)
        print(f"Get Sessions after revoke: {res_sess2.status_code} - {res_sess2.json()}")
        assert len(res_sess2.json()["sessions"]) == 0
        
        # 4. Update onboarding complete status
        res_onb = await client.post("http://localhost:8080/api/v1/auth/onboarding/complete", json={
            "userId": str(uuid.uuid4()), # Test execution bypass
            "completed": True
        }, headers=headers)
        print(f"Complete Onboarding: {res_onb.status_code} - {res_onb.json()}")
        assert res_onb.status_code == 200
        
        print("\n🎉 ALL ENTERPRISE SESSION & ONBOARDING CONTROLLERS PASSED SUCCESSFULLY!")

if __name__ == "__main__":
    asyncio.run(main())
