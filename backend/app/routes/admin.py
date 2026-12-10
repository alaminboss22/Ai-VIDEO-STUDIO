from datetime import datetime, timezone
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.admin_security import require_admin
from app.dependencies import DbSession, require_csrf
from app.models import ApiProvider, AuditLog, Project, User, VideoJob, AiModel, Skill, GithubRepository, GithubTool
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
def test_provider(provider: str, db: DbSession, admin: Admin, _csrf=Depends(require_csrf)):
    item = db.scalar(select(ApiProvider).where(ApiProvider.provider == provider))
    if not item or not item.api_key_encrypted:
        raise HTTPException(status_code=404, detail="Provider credentials are not configured")
    from app.provider_crypto import decrypt_secret
    from app.providers.healthcheck import check_provider
    result = check_provider(provider, decrypt_secret(item.api_key_encrypted), item.base_url)
    db.add(AuditLog(actor_user_id=admin.id, action="provider.connection_test",
                    target_type="api_provider", target_id=provider,
                    details_json={"status": result.status, "http_status": result.http_status}))
    db.commit()
    return {"ok": result.ok, "configured": True, "connection_test": result.status,
            "http_status": result.http_status, "message": result.message}

@router.get("/audit-logs")
def audit_logs(db: DbSession, admin: Admin, limit: int = 100):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(max(1,min(limit,200)))).all()
    return [{"id":r.id,"actor_user_id":r.actor_user_id,"action":r.action,"target_type":r.target_type,
             "target_id":r.target_id,"created_at":r.created_at} for r in rows]

class ModelInput(BaseModel):
    provider_id: str
    model_key: str = Field(min_length=1, max_length=120)
    display_name: str = Field(min_length=1, max_length=120)
    capability: str = Field(default="text", pattern="^(text|image|video|audio|embedding)$")
    enabled: bool = True
    settings_json: dict = Field(default_factory=dict)

class SkillInput(BaseModel):
    slug: str = Field(min_length=2, max_length=120, pattern="^[a-z0-9-]+$")
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=2000)
    version: str = Field(default="1.0.0", max_length=40)
    content: str = Field(min_length=1, max_length=200000)

class RepositoryInput(BaseModel):
    full_name: str = Field(min_length=3, max_length=200, pattern="^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
    default_branch: str = Field(default="main", max_length=100)

@router.get("/models")
def list_models(db: DbSession, admin: Admin):
    rows = db.scalars(select(AiModel).order_by(AiModel.display_name)).all()
    return [{"id":m.id,"provider_id":m.provider_id,"model_key":m.model_key,"display_name":m.display_name,
             "capability":m.capability,"enabled":m.enabled} for m in rows]

@router.post("/models", status_code=201)
def create_model(payload: ModelInput, db: DbSession, admin: Admin, _csrf=Depends(require_csrf)):
    provider = db.get(ApiProvider, payload.provider_id)
    if not provider:
        raise HTTPException(status_code=404, detail="Provider not found")
    model = AiModel(provider_id=payload.provider_id,model_key=payload.model_key,
        display_name=payload.display_name,capability=payload.capability,enabled=payload.enabled,
        settings_json=payload.settings_json)
    db.add(model)
    db.add(AuditLog(actor_user_id=admin.id,action="model.create",target_type="ai_model",
                    target_id=payload.model_key,details_json={"provider_id":payload.provider_id}))
    db.commit()
    return {"ok":True,"id":model.id}

@router.get("/skills")
def list_skills(db: DbSession, admin: Admin):
    rows = db.scalars(select(Skill).order_by(Skill.updated_at.desc())).all()
    return [{"id":s.id,"slug":s.slug,"name":s.name,"description":s.description,"version":s.version,
             "source":s.source,"is_active":s.is_active} for s in rows]

@router.post("/skills", status_code=201)
def create_skill(payload: SkillInput, db: DbSession, admin: Admin, _csrf=Depends(require_csrf)):
    if db.scalar(select(Skill).where(Skill.slug==payload.slug)):
        raise HTTPException(status_code=409,detail="Skill slug already exists")
    skill=Skill(slug=payload.slug,name=payload.name,description=payload.description,
                version=payload.version,content=payload.content,source="admin")
    db.add(skill)
    db.add(AuditLog(actor_user_id=admin.id,action="skill.create",target_type="skill",
                    target_id=payload.slug,details_json={}))
    db.commit()
    return {"ok":True,"id":skill.id}

@router.post("/skills/upload", status_code=201)
async def upload_skill_file(db: DbSession, admin: Admin, _csrf=Depends(require_csrf),
                            skill_file: UploadFile = File(...)):
    from app.skills.importer import import_skill_file
    filename = skill_file.filename or "uploaded-skill"
    raw = await skill_file.read(5 * 1024 * 1024 + 1)
    try:
        slug, name, markdown = import_skill_file(filename, raw)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if db.scalar(select(Skill).where(Skill.slug == slug)):
        raise HTTPException(status_code=409, detail="Skill slug already exists")
    skill = Skill(slug=slug, name=name, description="Imported Skill package",
                  version="1.0.0", content=markdown, source="upload")
    db.add(skill)
    db.add(AuditLog(actor_user_id=admin.id, action="skill.upload",
                    target_type="skill", target_id=slug,
                    details_json={"filename": filename, "bytes": len(raw)}))
    db.commit()
    return {"ok": True, "id": skill.id, "slug": slug, "name": name}

@router.get("/github/repositories")
def list_repositories(db: DbSession, admin: Admin):
    rows=db.scalars(select(GithubRepository).order_by(GithubRepository.full_name)).all()
    return [{"id":r.id,"full_name":r.full_name,"default_branch":r.default_branch,"is_active":r.is_active,"scan_status":r.scan_status,"last_scanned_at":r.last_scanned_at} for r in rows]

@router.post("/github/repositories", status_code=201)
def add_repository(payload: RepositoryInput, db: DbSession, admin: Admin, _csrf=Depends(require_csrf)):
    if db.scalar(select(GithubRepository).where(GithubRepository.full_name==payload.full_name)):
        raise HTTPException(status_code=409,detail="Repository already registered")
    repo=GithubRepository(full_name=payload.full_name,default_branch=payload.default_branch)
    db.add(repo)
    db.add(AuditLog(actor_user_id=admin.id,action="github.repository.add",target_type="github_repository",
                    target_id=payload.full_name,details_json={}))
    db.commit()
    return {"ok":True,"id":repo.id}

@router.get("/jobs")
def list_jobs(db: DbSession, admin: Admin, limit: int = 100):
    rows=db.scalars(select(VideoJob).order_by(VideoJob.created_at.desc()).limit(max(1,min(limit,200)))).all()
    return [{"id":j.id,"owner_id":j.owner_id,"project_id":j.project_id,"status":j.status,
             "stage":j.stage,"progress":j.progress,"error":j.error_message,
             "plan_title":(j.plan_json or {}).get("title"),
             "created_at":j.created_at,"started_at":j.started_at,"finished_at":j.finished_at}
            for j in rows]


@router.post("/github/repositories/{repository_id}/scan")
def scan_github_repository(repository_id: str, db: DbSession, admin: Admin, _csrf=Depends(require_csrf)):
    from app.github_scanner import scan_repository, GithubScanError
    from app.settings import settings
    repo = db.get(GithubRepository, repository_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    try:
        detected = scan_repository(repo.full_name, repo.default_branch, settings.github_token or None)
    except GithubScanError as exc:
        repo.scan_status = "failed"
        db.add(AuditLog(actor_user_id=admin.id, action="github.repository.scan_failed",
            target_type="github_repository", target_id=repo.full_name, details_json={}))
        db.commit()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    existing = {tool.file_path: tool for tool in db.scalars(
        select(GithubTool).where(GithubTool.repository_id == repo.id)).all()}
    for item in detected:
        tool = existing.get(item["file_path"])
        manifest = {"kind":item["kind"],"size_bytes":item["size_bytes"]}
        if tool:
            changed = tool.blob_sha != item["blob_sha"]
            tool.tool_name=item["tool_name"]
            tool.blob_sha=item["blob_sha"]
            tool.language=item["language"]
            tool.manifest_json=manifest
            if changed:
                tool.review_status="pending_review"
                tool.enabled=False
        else:
            db.add(GithubTool(repository_id=repo.id,tool_name=item["tool_name"],
                file_path=item["file_path"],blob_sha=item["blob_sha"],language=item["language"],
                manifest_json=manifest,review_status="pending_review",enabled=False))
    repo.scan_status="complete"
    repo.last_scanned_at=datetime.now(timezone.utc)
    db.add(AuditLog(actor_user_id=admin.id,action="github.repository.scan",
        target_type="github_repository",target_id=repo.full_name,details_json={"detected":len(detected)}))
    db.commit()
    return {"ok":True,"detected":len(detected),"tools":detected}

@router.get("/github/repositories/{repository_id}/tools")
def list_github_tools(repository_id: str, db: DbSession, admin: Admin):
    repo=db.get(GithubRepository,repository_id)
    if not repo:
        raise HTTPException(status_code=404,detail="Repository not found")
    rows=db.scalars(select(GithubTool).where(GithubTool.repository_id==repo.id).order_by(GithubTool.file_path)).all()
    return [{"id":t.id,"tool_name":t.tool_name,"file_path":t.file_path,"blob_sha":t.blob_sha,
        "language":t.language,"kind":(t.manifest_json or {}).get("kind"),
        "review_status":t.review_status,"enabled":t.enabled} for t in rows]

@router.post("/github/tools/{tool_id}/review")
def review_github_tool(tool_id: str, payload: dict, db: DbSession, admin: Admin, _csrf=Depends(require_csrf)):
    decision=payload.get("decision") if isinstance(payload,dict) else None
    if decision not in {"approve","reject"}:
        raise HTTPException(status_code=422,detail="Decision must be approve or reject")
    tool=db.get(GithubTool,tool_id)
    if not tool:
        raise HTTPException(status_code=404,detail="GitHub tool not found")
    tool.review_status="approved" if decision=="approve" else "rejected"
    tool.enabled=decision=="approve"
    db.add(AuditLog(actor_user_id=admin.id,action="github.tool."+decision,
        target_type="github_tool",target_id=tool.id,details_json={"path":tool.file_path,"execution":"not_enabled"}))
    db.commit()
    return {"ok":True,"id":tool.id,"review_status":tool.review_status,"execution_enabled":False}


@router.get("/tool-jobs")
def list_tool_execution_jobs(db:DbSession,admin:Admin,limit:int=100):
    from app.models import ToolExecutionJob
    rows=db.scalars(select(ToolExecutionJob).order_by(ToolExecutionJob.created_at.desc()).limit(max(1,min(limit,200)))).all()
    return [{"id":j.id,"owner_id":j.owner_id,"tool_id":j.tool_id,"status":j.status,"progress":j.progress,"stage":j.stage,
             "error":j.error_message,"attempt_count":j.attempt_count,"created_at":j.created_at,
             "started_at":j.started_at,"finished_at":j.finished_at} for j in rows]

@router.post("/tool-jobs/{job_id}/cancel")
def cancel_tool_execution_job(job_id:str,db:DbSession,admin:Admin,_csrf=Depends(require_csrf)):
    from app.models import ToolExecutionJob
    job=db.get(ToolExecutionJob,job_id)
    if not job: raise HTTPException(status_code=404,detail="Tool job not found")
    if job.status=="queued":
        job.status="cancelled";job.stage="cancelled";job.progress=100
        job.finished_at=datetime.now(timezone.utc)
    elif job.status=="running":
        job.status="cancelling";job.stage="cancelling"
    else:
        raise HTTPException(status_code=409,detail="Job is not queued or running")
    db.add(AuditLog(actor_user_id=admin.id,action="github.tool_job.cancel",
        target_type="tool_execution_job",target_id=job.id,details_json={}))
    db.commit()
    return {"ok":True,"id":job.id,"status":job.status}


@router.post("/tool-jobs/{job_id}/retry",status_code=202)
def retry_tool_execution_job(job_id:str,db:DbSession,admin:Admin,_csrf=Depends(require_csrf)):
    from uuid import uuid4
    from app.models import ToolExecutionJob
    source=db.get(ToolExecutionJob,job_id)
    if not source: raise HTTPException(status_code=404,detail="Tool job not found")
    if source.status not in {"failed","interrupted"}:
        raise HTTPException(status_code=409,detail="Only failed or interrupted jobs can be retried")
    retry=ToolExecutionJob(id=str(uuid4()),owner_id=source.owner_id,tool_id=source.tool_id,
        input_json=source.input_json or {},status="queued",stage="queued",progress=0)
    db.add(retry)
    db.flush()
    db.add(AuditLog(actor_user_id=admin.id,action="github.tool_job.retry",
        target_type="tool_execution_job",target_id=retry.id,details_json={"source_job_id":source.id}))
    db.commit()
    return {"ok":True,"id":retry.id,"status":retry.status,"retry_of":source.id}


@router.get("/worker/health")
def worker_health(db: DbSession, admin: Admin):
    from datetime import timedelta
    from app.models import SystemSetting
    now = datetime.now(timezone.utc)
    rows = db.scalars(select(SystemSetting).where(
        SystemSetting.key.like("worker_health:%")
    ).order_by(SystemSetting.updated_at.desc()).limit(20)).all()
    workers = []
    for row in rows:
        data = row.value_json or {}
        try:
            heartbeat = datetime.fromisoformat(data.get("heartbeat_at", ""))
            if heartbeat.tzinfo is None:
                heartbeat = heartbeat.replace(tzinfo=timezone.utc)
            age = max(0, int((now - heartbeat).total_seconds()))
        except (TypeError, ValueError):
            age = None
        state = data.get("state", "unknown")
        healthy = age is not None and age <= 45 and state != "stopped"
        workers.append({**data, "heartbeat_age_seconds": age,
                        "health": "healthy" if healthy else "stale_or_stopped"})
    return {"workers": workers, "checked_at": now.isoformat()}


@router.get("/tool-jobs/{job_id}/logs")
def tool_job_execution_logs(job_id: str, db: DbSession, admin: Admin, limit: int = 100):
    from app.models import ToolExecutionJob
    job = db.get(ToolExecutionJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Tool job not found")
    rows = db.scalars(select(AuditLog).where(
        AuditLog.target_type == "tool_execution_job",
        AuditLog.target_id == job_id,
        AuditLog.action.like("tool_job.%")
    ).order_by(AuditLog.created_at.asc()).limit(max(1, min(limit, 200)))).all()
    return {"job_id": job_id, "logs": [
        {"action": row.action, "details": row.details_json or {},
         "created_at": row.created_at}
        for row in rows
    ]}
