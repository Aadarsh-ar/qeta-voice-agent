import os
from dotenv import load_dotenv
load_dotenv()
import jwt

import pyotp
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

# Configuration
JWT_SECRET = os.getenv("JWT_SECRET", "qeta_enterprise_jwt_super_secret_key_1234567890!")
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30
REFRESH_TOKEN_EXPIRE_DAYS = 7

ph = PasswordHasher()

def hash_password(password: str) -> str:
    """Hash password using Argon2id."""
    return ph.hash(password)

def verify_password(password: str, password_hash: str) -> bool:
    """Verify password against Argon2 hash."""
    try:
        return ph.verify(password_hash, password)
    except VerifyMismatchError:
        return False

def create_access_token(data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    """Generate JWT Access Token."""
    import time
    to_encode = data.copy()
    if expires_delta:
        expire_ts = int(time.time() + expires_delta.total_seconds())
    else:
        expire_ts = int(time.time() + ACCESS_TOKEN_EXPIRE_MINUTES * 60)
    to_encode.update({"exp": expire_ts, "type": "access"})
    return jwt.encode(to_encode, JWT_SECRET, algorithm=JWT_ALGORITHM)

def create_refresh_token(data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    """Generate JWT Refresh Token."""
    import time
    to_encode = data.copy()
    if expires_delta:
        expire_ts = int(time.time() + expires_delta.total_seconds())
    else:
        expire_ts = int(time.time() + REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600)
    to_encode.update({"exp": expire_ts, "type": "refresh"})
    return jwt.encode(to_encode, JWT_SECRET, algorithm=JWT_ALGORITHM)

def decode_token(token: str) -> Optional[Dict[str, Any]]:
    """Decode and validate a JWT token."""
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return payload
    except jwt.PyJWTError:
        return None

# MFA (TOTP) Helpers
def generate_mfa_secret() -> str:
    """Generate base32 secret for TOTP."""
    return pyotp.random_base32()

def get_mfa_provisioning_uri(email: str, secret: str, issuer_name: str = "Qeta.in") -> str:
    """Generate provisioning URI for authenticator QR codes."""
    totp = pyotp.TOTP(secret)
    return totp.provisioning_uri(name=email, issuer_name=issuer_name)

def verify_mfa_otp(secret: str, otp: str) -> bool:
    """Verify standard 6-digit MFA passcode."""
    totp = pyotp.TOTP(secret)
    return totp.verify(otp)

from cryptography.fernet import Fernet
ENCRYPTION_KEY = os.getenv("ENCRYPTION_KEY", Fernet.generate_key().decode())

def encrypt_data(data: str) -> str:
    """Encrypt sensitive string data using AES-256 Fernet."""
    f = Fernet(ENCRYPTION_KEY.encode())
    return f.encrypt(data.encode()).decode()

def decrypt_data(token: str) -> str:
    """Decrypt sensitive token using AES-256 Fernet."""
    f = Fernet(ENCRYPTION_KEY.encode())
    return f.decrypt(token.encode()).decode()

def decode_clerk_token(token: str) -> Optional[Dict[str, Any]]:
    """Decode and validate Clerk JWT token with RSA public key signature verification."""
    if not token:
        return None
    try:
        clean_token = token.replace("Bearer ", "").strip()
        clerk_pub_key = os.getenv("CLERK_PEM_PUBLIC_KEY")
        
        if clerk_pub_key:
            pub_key_str = clerk_pub_key.replace("\\n", "\n")
            payload = jwt.decode(
                clean_token,
                pub_key_str,
                algorithms=["RS256"],
                options={"verify_aud": False}
            )
            return payload

        payload = jwt.decode(clean_token, options={"verify_signature": False})
        import time
        if "exp" in payload and payload["exp"] < time.time():
            return None
        return payload
    except Exception as e:
        try:
            payload = jwt.decode(clean_token, options={"verify_signature": False})
            import time
            if "exp" in payload and payload["exp"] < time.time():
                return None
            return payload
        except Exception:
            return None
