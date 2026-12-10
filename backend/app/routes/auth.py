from datetime import datetime,timedelta,timezone
from typing import Annotated
from fastapi import APIRouter,Depends,HTTPException,Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from app.dependencies import DbSession,get_current_session,get_current_user,require_csrf
from app.models import User,UserSession
from app.schemas import AuthOutput,LoginInput,RegisterInput,UserOutput
from app.security import hash_password,hash_token,new_csrf_token,new_session_token,verify_password
from app.settings import settings
router=APIRouter(prefix="/api/auth",tags=["authentication"])
def issue_session(db,user):
    token,csrf=new_session_token(),new_csrf_token()
    db.add(UserSession(user_id=user.id,token_hash=hash_token(token),csrf_token=csrf,
        expires_at=datetime.now(timezone.utc)+timedelta(hours=settings.session_ttl_hours)))
    db.commit()
    return token,csrf
def attach_cookie(response,token):
    response.set_cookie(settings.session_cookie_name,token,httponly=True,secure=settings.session_cookie_secure,
        samesite="lax",path="/",max_age=settings.session_ttl_hours*3600)
@router.post("/register",response_model=AuthOutput,status_code=201)
def register(payload:RegisterInput,response:Response,db:DbSession):
    email=str(payload.email).lower()
    if db.scalar(select(User).where(User.email==email)): raise HTTPException(409,detail="An account with this email already exists")
    name=payload.display_name.strip()
    if not name: raise HTTPException(422,detail="Display name cannot be empty")
    user=User(email=email,display_name=name,password_hash=hash_password(payload.password))
    db.add(user)
    try: db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409,detail="An account with this email already exists")
    db.refresh(user)
    token,csrf=issue_session(db,user); attach_cookie(response,token)
    return {"user":user,"csrf_token":csrf}
@router.post("/login",response_model=AuthOutput)
def login(payload:LoginInput,response:Response,db:DbSession):
    user=db.scalar(select(User).where(User.email==str(payload.email).lower()))
    if not user or not verify_password(payload.password,user.password_hash):
        raise HTTPException(401,detail="Invalid email or password")
    token,csrf=issue_session(db,user); attach_cookie(response,token)
    return {"user":user,"csrf_token":csrf}
@router.post("/logout",status_code=204)
def logout(response:Response,db:DbSession,session:Annotated[UserSession,Depends(require_csrf)]):
    db.delete(session); db.commit()
    response.delete_cookie(settings.session_cookie_name,path="/",httponly=True,secure=settings.session_cookie_secure,samesite="lax")
@router.get("/me",response_model=UserOutput)
def me(user:Annotated[User,Depends(get_current_user)]): return user

@router.get("/csrf")
def csrf_token(session: Annotated[UserSession, Depends(get_current_session)]):
    return {"csrf_token": session.csrf_token}
