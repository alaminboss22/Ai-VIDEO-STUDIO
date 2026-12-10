import hashlib,secrets
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError,VerifyMismatchError
_hasher=PasswordHasher()
def hash_password(password:str)->str: return _hasher.hash(password)
def verify_password(password:str,encoded:str)->bool:
    try: return _hasher.verify(encoded,password)
    except (VerifyMismatchError,InvalidHashError): return False
def new_session_token()->str: return secrets.token_urlsafe(48)
def hash_token(token:str)->str: return hashlib.sha256(token.encode()).hexdigest()
def new_csrf_token()->str: return secrets.token_urlsafe(32)
