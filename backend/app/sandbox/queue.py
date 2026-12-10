"""Persistent queue consumer for approved GitHub Python tool jobs.

Run only in a dedicated worker environment with Docker access. Never import this
consumer into the public API process.
"""
from datetime import datetime, timezone
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from app.models import ToolExecutionJob, GithubTool, GithubRepository
from app.sandbox.worker import execute_approved_python_tool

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
    ).values(status="running", started_at=now,
             attempt_count=ToolExecutionJob.attempt_count + 1))
    if claimed.rowcount != 1:
        db.rollback()
        return None
    db.commit()
    return candidate.id

def run_one_tool_job(db: Session):
    job_id = claim_one(db)
    if not job_id:
        return None
    job = db.get(ToolExecutionJob, job_id)
    if not job:
        return None
    try:
        tool = db.get(GithubTool, job.tool_id)
        repo = db.get(GithubRepository, tool.repository_id) if tool else None
        if not tool or tool.review_status != "approved" or not tool.enabled:
            raise RuntimeError("Tool approval is no longer active")
        if not repo or not repo.is_active:
            raise RuntimeError("Repository is no longer active")
        result = execute_approved_python_tool(db, tool.id, job.input_json or {})
        job.result_json = {
            "exit_code": int(result["exit_code"]),
            "stdout": str(result["stdout"])[:32768],
            "stderr": str(result["stderr"])[:32768],
            "timed_out": bool(result["timed_out"]),
        }
        job.status = "succeeded" if result["exit_code"] == 0 and not result["timed_out"] else "failed"
        if job.status == "failed":
            job.error_message = "Tool process failed or exceeded its time limit"
    except Exception:
        job.status = "failed"
        job.error_message = "Execution unavailable or tool failed validation"
        job.result_json = {"exit_code": None, "stdout": "", "stderr": "", "timed_out": False}
    job.finished_at = datetime.now(timezone.utc)
    db.commit()
    return {"id": job.id, "status": job.status}
