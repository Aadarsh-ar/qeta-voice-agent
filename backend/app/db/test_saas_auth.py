import asyncio
import httpx
from backend.app.core.security import encrypt_data, decrypt_data

async def main():
    print("Testing Enterprise Authentication Upgrades...")
    
    # 1. Test Field Encryption
    print("\nVerifying AES-256 Fernet field-level encryption...")
    secret_text = "mock_secret_token_aes256_test_data"
    enc = encrypt_data(secret_text)
    dec = decrypt_data(enc)
    print(f"Original: {secret_text}\nEncrypted: {enc}\nDecrypted: {dec}")
    assert secret_text == dec, "Encryption or decryption failed"
    assert secret_text != enc, "Data was not encrypted"
    
    # 2. Test Magic Link Flow via API
    print("\nVerifying passwordless Magic Link API...")
    async with httpx.AsyncClient(timeout=10.0) as client:
        # Request Magic Link
        magic_url = "http://localhost:8080/api/v1/auth/magic-link"
        res_magic = await client.post(magic_url, json={"email": "magic_user@example.com"})
        print(f"Request Magic Link: {res_magic.status_code} - {res_magic.json()}")
        assert res_magic.status_code == 200, "Failed to request magic link"
        token = res_magic.json()["token"]
        
        # Verify Magic Link
        verify_url = "http://localhost:8080/api/v1/auth/magic-link/verify"
        res_verify = await client.post(verify_url, json={"token": token})
        print(f"Verify Magic Link: {res_verify.status_code} - {res_verify.json()}")
        assert res_verify.status_code == 200, "Failed to verify magic link"
        assert "access_token" in res_verify.json(), "Access token missing in magic login response"
        
        # 3. Test Google OAuth login
        print("\nVerifying Google OAuth login...")
        google_url = "http://localhost:8080/api/v1/auth/oauth/google"
        res_google = await client.post(google_url, json={"credential": "google_test_credential_token_12345"})
        print(f"Google Login Response: {res_google.status_code} - {res_google.json()}")
        assert res_google.status_code == 200, "Failed Google OAuth login"
        
        # 4. Test Microsoft OAuth login
        print("\nVerifying Microsoft OAuth login...")
        ms_url = "http://localhost:8080/api/v1/auth/oauth/microsoft"
        res_ms = await client.post(ms_url, json={"credential": "microsoft_test_credential_token_abcde"})
        print(f"Microsoft Login Response: {res_ms.status_code} - {res_ms.json()}")
        assert res_ms.status_code == 200, "Failed Microsoft OAuth login"

    print("\n🎉 ALL ENTERPRISE SAAS AUTHENTICATION UPGRADES VERIFIED SUCCESSFULLY!")

if __name__ == '__main__':
    asyncio.run(main())
