import asyncio
import httpx
import uuid

async def main():
    print("Testing Redesigned Enterprise IAM System...")
    
    email = f"iam_test_{uuid.uuid4().hex[:6]}@example.com"
    async with httpx.AsyncClient() as client:
        # 1. Sign Up
        res_signup = await client.post("http://localhost:8080/api/v1/auth/register", json={
            "email": email,
            "password": "CompliantPassword123!",
            "role": "owner",
            "tenantId": str(uuid.uuid4())
        })
        print(f"Signup: {res_signup.status_code} - {res_signup.json()}")
        assert res_signup.status_code == 200

        # 2. Login & Session Creation
        res_login = await client.post("http://localhost:8080/api/v1/auth/login", json={
            "email": email,
            "password": "CompliantPassword123!"
        })
        print(f"Login: {res_login.status_code} - {res_login.json()}")
        assert res_login.status_code == 200
        
        token = res_login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # 3. Retrieve Active Device Sessions
        res_sess = await client.get("http://localhost:8080/api/v1/auth/sessions", headers=headers)
        print(f"Sessions: {res_sess.status_code} - {res_sess.json()}")
        assert res_sess.status_code == 200
        sessions = res_sess.json()["sessions"]
        assert len(sessions) > 0, "No device session recorded!"
        
        # 4. Revoke Sibling Session
        sess_id = sessions[0]["id"]
        res_rev = await client.post("http://localhost:8080/api/v1/auth/sessions/revoke", json={
            "sessionId": sess_id
        }, headers=headers)
        print(f"Revoke specific session: {res_rev.status_code} - {res_rev.json()}")
        assert res_rev.status_code == 200

        print("\n🎉 REDESIGNED ENTERPRISE IAM SYSTEM VERIFIED SUCCESSFULLY!")

if __name__ == "__main__":
    asyncio.run(main())
