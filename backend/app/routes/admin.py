from datetime import datetime, timezone
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.admin_security import require_admin
from app.dependencies import DbSession, require_csrf
from app.models import ApiProvider, AuditLog, Project, User, VideoJob
from app.provider_crypto import encrypt_secret, mask_secret

router = APIRouter(prefix="/api/admin", tags=["admin"])
Admin = Annotated[User, Depends(require_admin)]

class ProviderInput(BaseModel):
    provider: str = Field(min_length=2, max_length=40, pattern="^[a-z0-9_-]+$")
    display_name: str = Field(min_length=2, max_length=80)
    api_key: str | None = Field(default=None, min_length=8, max_length=500)
    base_url: str | None = Field(default=None, max_length=500)
    enabled: bool = False
    settings_json: dict = Field(default_factory=dict)

@router.get("/overview")
def overview(db: DbSession, admin: Admin):
    return {
        "users": db.scalar(select(func.count(User.id))) or 0,
        "projects": db.scalar(select(func.count(Project.id))) or 0,
        "providers": db.scalar(select(func.count(ApiProvider.id))) or 0,
        "active_providers": db.scalar(select(func.count(ApiProvider.id)).where(ApiProvider.enabled.is_(True))) or 0,
        "jobs": db.scalar(select(func.count(VideoJob.id))) or 0,
        "admin": {"id": admin.id, "email": admin.email, "display_name": admin.display_name},
    }

@router.get("/users")
def users(db: DbSession, admin: Admin, limit: int = 100, offset: int = 0):
    limit = max(1, min(limit, 200))
    rows = db.scalars(select(User).order_by(User.created_at.desc()).offset(offset).limit(limit)).all()
    return [{"id":u.id,"email":u.email,"display_name":u.display_name,"role":u.role,"created_at":u.created_at} for u in rows]

@router.get("/providers")
def providers(db: DbSession, admin: Admin):
    rows = db.scalars(select(ApiProvider).order_by(ApiProvider.display_name)).all()
    return [{"id":p.id,"provider":p.provider,"display_name":p.display_name,"base_url":p.base_url,
             "enabled":p.enabled,"api_key_masked":p.api_key_masked,"has_api_key":bool(p.api_key_encrypted),
             "settings":p.settings_json or {}} for p in rows]

@router.put("/providers/{provider}")
def save_provider(provider: str, payload: ProviderInput, db: DbSession, admin: Admin, _csrf=Depends(require_csrf)):
    if provider != payload.provider:
        raise HTTPException(status_code=422, detail="Provider path and payload must match")
    item = db.scalar(select(ApiProvider).where(ApiProvider.provider == provider))
    if not item:
        item = ApiProvider(provider=provider, display_name=payload.display_name)
        db.add(item)
    item.display_name = payload.display_name
    item.base_url = payload.base_url
    item.enabled = payload.enabled
    item.settings_json = payload.settings_json
    if payload.api_key:
        item.api_key_encrypted = encrypt_secret(payload.api_key)
        item.api_key_masked = mask_secret(payload.api_key)
    item.updated_at = datetime.now(timezone.utc)
    db.add(AuditLog(actor_user_id=admin.id, action="provider.upsert", target_type="api_provider",
                    target_id=provider, details_json={"enabled":payload.enabled}))
    db.commit()
    return {"ok":True,"provider":provider,"has_api_key":bool(item.api_key_encrypted),
            "api_key_masked":item.api_key_masked,"enabled":item.enabled}

@router.post("/providers/{provider}/test")
def test_provider(provider: str, db: DbSession, admin: Admin):
    item = db.scalar(select(ApiProvider).where(ApiProvider.provider == provider))
    if not item or not item.api_key_encrypted:
        raise HTTPException(status_code=404, detail="Provider credentials are not configured")
    # Credential presence is checked here. Live provider validation is performed by the provider adapter stage.
    return {"ok":True,"configured":True,"connection_test":"pending_adapter",
            "message":"Credentials are stored. Live API test will be enabled with provider adapters."}

@router.get("/audit-logs")
def audit_logs(db: DbSession, admin: Admin, limit: int = 100):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(max(1,min(limit,200)))).all()
    return [{"id":r.id,"actor_user_id":r.actor_user_id,"action":r.action,"target_type":r.target_type,
             "target_id":r.target_id,"created_at":r.created_at} for r in rows]
