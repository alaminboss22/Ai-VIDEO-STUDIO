"""Persistent queue consumer for approved GitHub Python tool jobs.

Only import/run this module from a dedicated worker process with Docker access.
"""
from datetime import datetime, timezone, timedelta
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from app.models import ToolExecutionJob, GithubTool, GithubRepository, AuditLog
from app.sandbox.worker import execute_approved_python_tool
from app.sandbox.docker_runner import SandboxCancelled
from app.database import SessionLocal

STALE_JOB_SECONDS = 120

def recover_stale_jobs(db: Session, *, now=None):
    """Mark abandoned claims interrupted; never auto-requeue uncertain executions."""
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(seconds=STALE_JOB_SECONDS)
    rows = db.scalars(select(ToolExecutionJob).where(
        ToolExecutionJob.status == "running",
        ToolExecutionJob.started_at < cutoff,
    )).all()
    for job in rows:
        job.status = "interrupted"
        job.stage = "interrupted"
        job.progress = 100
        job.error_message = "Worker stopped unexpectedly; review before retrying"
        job.finished_at = now
    for job in rows:
        db.add(AuditLog(actor_user_id=None, action='tool_job.interrupted',
            target_type='tool_execution_job', target_id=job.id,
            details_json={'reason':'stale_worker_heartbeat'}))
    if rows:
        db.commit()
    return len(rows)

def claim_one(db: Session):
    candidate = db.scalar(select(ToolExecutionJob).where(
        ToolExecutionJob.status == "queued"
    ).order_by(ToolExecutionJob.created_at).limit(1))
    if not candidate:
        return None
    now = datetime.now(timezone.utc)
    claimed = db.execute(update(ToolExecutionJob).where(
        ToolExecutionJob.id == candidate.id,
        ToolExecutionJob.status == "queued"
    ).values(status="running", stage="starting", progress=5, started_at=now,
             attempt_count=ToolExecutionJob.attempt_count + 1))
    if claimed.rowcount != 1:
        db.rollback()
        return None
    db.commit()
    return candidate.id

def run_one_tool_job(db: Session):
    recover_stale_jobs(db)
    job_id = claim_one(db)
    if not job_id:
        return None
    job = db.get(ToolExecutionJob, job_id)
    if not job:
        return None
    db.add(AuditLog(actor_user_id=None, action='tool_job.started',
        target_type='tool_execution_job', target_id=job.id,
        details_json={'attempt':job.attempt_count}))
    db.commit()
    try:
        job.stage = "validating"
        job.progress = 10
        db.commit()
        tool = db.get(GithubTool, job.tool_id)
        repo = db.get(GithubRepository, tool.repository_id) if tool else None
        if not tool or tool.review_status != "approved" or not tool.enabled:
            raise RuntimeError("Tool approval is no longer active")
        if not repo or not repo.is_active:
            raise RuntimeError("Repository is no longer active")

        def cancellation_requested():
            with SessionLocal() as check_db:
                current = check_db.get(ToolExecutionJob, job_id)
                return current is None or current.status in {"cancelling", "cancelled"}

        if cancellation_requested():
            raise SandboxCancelled("Cancelled before container start")
        job.stage = "running_sandbox"
        job.progress = 35
        db.commit()
        result = execute_approved_python_tool(db, tool.id, job.input_json or {},
                                              cancel_check=cancellation_requested)
        if cancellation_requested():
            raise SandboxCancelled("Cancelled by administrator")
        job.result_json = {
            "exit_code": int(result["exit_code"]),
            "stdout": str(result["stdout"])[:32768],
            "stderr": str(result["stderr"])[:32768],
            "timed_out": bool(result["timed_out"]),
        }
        job.status = "succeeded" if result["exit_code"] == 0 and not result["timed_out"] else "failed"
        if job.status == "succeeded":
            job.progress = 100
            job.stage = "completed"
        else:
            job.progress = 100
            job.stage = "failed"
            job.error_message = "Tool process failed or exceeded its time limit"
    except SandboxCancelled:
        job.status = "cancelled"
        job.progress = 100
        job.stage = "cancelled"
        job.error_message = "Cancelled by administrator"
        job.result_json = {"exit_code": None, "stdout": "", "stderr": "", "timed_out": False}
    except Exception:
        job.status = "failed"
        job.progress = 100
        job.stage = "failed"
        job.error_message = "Execution unavailable or tool failed validation"
        job.result_json = {"exit_code": None, "stdout": "", "stderr": "", "timed_out": False}
    job.finished_at = datetime.now(timezone.utc)
    db.add(AuditLog(actor_user_id=None, action='tool_job.'+job.status,
        target_type='tool_execution_job', target_id=job.id,
        details_json={'stage':job.stage,'attempt':job.attempt_count,
                      'exit_code':(job.result_json or {}).get('exit_code')}))
    db.commit()
    return {"id": job.id, "status": job.status, "progress": job.progress, "stage": job.stage}
