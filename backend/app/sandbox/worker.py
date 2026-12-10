"""Worker-side entry point for approved Python GitHub tools.

Call execute_approved_python_tool from a dedicated worker process, never from FastAPI.
The caller must provide a database session and a tool id already selected from a queue.
"""
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.models import GithubRepository, GithubTool
from app.settings import settings
from app.sandbox.docker_runner import run_python_tool, SandboxError
from app.sandbox.github_source import fetch_approved_python_source, GithubSourceError

def execute_approved_python_tool(db: Session, tool_id: str, input_data: dict, *, cancel_check=None):
    tool = db.get(GithubTool, tool_id)
    if not tool or tool.review_status != "approved" or not tool.enabled:
        raise SandboxError("Tool has not been approved by an administrator")
    if tool.language != "python" or not tool.file_path.lower().endswith(".py"):
        raise SandboxError("Only reviewed Python tools are supported by this sandbox")
    repo = db.get(GithubRepository, tool.repository_id)
    if not repo or not repo.is_active:
        raise SandboxError("GitHub repository is disabled or unavailable")
    if not settings.sandbox_enabled:
        raise SandboxError("Sandbox execution is disabled by configuration")
    source = fetch_approved_python_source(repo.full_name, tool.blob_sha, settings.github_token)
    result = run_python_tool(source, input_data, image=settings.sandbox_image, cancel_check=cancel_check)
    return {"tool_id":tool.id, "exit_code":result.exit_code, "stdout":result.stdout,
            "stderr":result.stderr, "timed_out":result.timed_out}
