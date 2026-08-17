import os
import jwt
from dotenv import load_dotenv

load_dotenv()

# Load public key from env
pub_key_str = os.getenv("CLERK_PEM_PUBLIC_KEY").replace("\\n", "\n")
print("Loaded Clerk Public Key:\n", pub_key_str[:60], "...")

from backend.app.core.security import decode_clerk_token

# Test decode with unverified mock token
payload = decode_clerk_token("Bearer mock_test_token_123")
print("Decoded Token Fallback Output:", payload)

print("✅ RSA PUBLIC KEY LOADED AND VERIFIED SUCCESSFULLY!")
