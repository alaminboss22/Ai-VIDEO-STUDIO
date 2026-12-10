import secrets
from datetime import datetime,timezone
from typing import Annotated
from fastapi import Cookie,Depends,Header,HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User,UserSession
from app.security import hash_token
from app.settings import settings
DbSession=Annotated[Session,Depends(get_db)]
def get_current_session(db:DbSession,token:Annotated[str|None,Cookie(alias=settings.session_cookie_name)]=None)->UserSession:
    if not token: raise HTTPException(401,detail="Authentication required")
    item=db.scalar(select(UserSession).where(UserSession.token_hash==hash_token(token)))
    if not item: raise HTTPException(401,detail="Session invalid")
    expiry=item.expires_at
    if expiry.tzinfo is None: expiry=expiry.replace(tzinfo=timezone.utc)
    if expiry<=datetime.now(timezone.utc):
        db.delete(item); db.commit()
        raise HTTPException(401,detail="Session expired")
    return item
def get_current_user(db:DbSession,session:Annotated[UserSession,Depends(get_current_session)])->User:
    user=db.get(User,session.user_id)
    if not user or not user.is_active: raise HTTPException(401,detail="User account is unavailable")
    return user
def require_csrf(session:Annotated[UserSession,Depends(get_current_session)],csrf:Annotated[str|None,Header(alias="X-CSRF-Token")]=None)->UserSession:
    if not csrf or not secrets.compare_digest(csrf,session.csrf_token):
        raise HTTPException(403,detail="CSRF validation failed")
    return session
