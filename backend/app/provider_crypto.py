from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException
from app.settings import settings

def _fernet():
    if not settings.secret_encryption_key:
        raise HTTPException(status_code=503, detail="SECRET_ENCRYPTION_KEY is not configured")
    try:
        return Fernet(settings.secret_encryption_key.encode())
    except Exception:
        raise HTTPException(status_code=500, detail="Invalid secret encryption configuration")

def encrypt_secret(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()

def decrypt_secret(value: str) -> str:
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken:
        raise HTTPException(status_code=500, detail="Stored provider credential cannot be decrypted")

def mask_secret(value: str) -> str:
    return "••••••••" + value[-4:]
