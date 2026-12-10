from uuid import uuid4
from fastapi.testclient import TestClient
from app.database import Base, engine, SessionLocal
from app.main import app
from app.models import GithubRepository, GithubTool, ToolExecutionJob, User
from app.sandbox.queue import claim_one

Base.metadata.create_all(bind=engine)

def test_user_can_queue_only_admin_approved_python_tool():
    client=TestClient(app)
    registered=client.post("/api/auth/register",json={
        "email":f"{uuid4().hex}@example.com","password":"a-long-test-password-123","display_name":"Tool User"
    })
    csrf=registered.json()["csrf_token"]
    with SessionLocal() as db:
        repo=GithubRepository(full_name="sample/tool-repo",default_branch="main",is_active=True)
        db.add(repo);db.commit();db.refresh(repo)
        tool=GithubTool(repository_id=repo.id,tool_name="render_helper",file_path="tools/render.py",
            blob_sha="a"*40,language="python",review_status="approved",enabled=True)
        db.add(tool);db.commit();tool_id=tool.id
    response=client.post("/api/tool-jobs",json={"tool_id":tool_id,"input_data":{"prompt":"hello"}},
        headers={"X-CSRF-Token":csrf})
    assert response.status_code==202,response.text
    job_id=response.json()["id"]
    own=client.get("/api/tool-jobs")
    assert own.status_code==200
    assert any(item["id"]==job_id and item["status"]=="queued" for item in own.json())

def test_user_cannot_queue_unapproved_tool():
    client=TestClient(app)
    registered=client.post("/api/auth/register",json={
        "email":f"{uuid4().hex}@example.com","password":"a-long-test-password-123","display_name":"Tool User"
    })
    csrf=registered.json()["csrf_token"]
    with SessionLocal() as db:
        repo=GithubRepository(full_name="sample/pending-repo",default_branch="main",is_active=True)
        db.add(repo);db.commit();db.refresh(repo)
        tool=GithubTool(repository_id=repo.id,tool_name="pending",file_path="tools/pending.py",
            blob_sha="b"*40,language="python",review_status="pending_review",enabled=False)
        db.add(tool);db.commit();tool_id=tool.id
    response=client.post("/api/tool-jobs",json={"tool_id":tool_id,"input_data":{}},
        headers={"X-CSRF-Token":csrf})
    assert response.status_code==404

def test_queue_claim_is_single_winner():
    with SessionLocal() as db:
        db.query(ToolExecutionJob).filter(ToolExecutionJob.status=="queued").delete(synchronize_session=False)
        db.commit()
        user=User(email=f"{uuid4().hex}@example.com",password_hash="test-hash",display_name="Queue Test",role="user")
        db.add(user);db.commit();db.refresh(user)
        user_id=user.id
        repo=GithubRepository(full_name="sample/claim-repo",default_branch="main",is_active=True)
        db.add(repo);db.commit();db.refresh(repo)
        tool=GithubTool(repository_id=repo.id,tool_name="claim",file_path="claim.py",
            blob_sha="c"*40,language="python",review_status="approved",enabled=True)
        db.add(tool);db.commit();db.refresh(tool)
        job=ToolExecutionJob(owner_id=user_id,tool_id=tool.id,input_json={},status="queued")
        db.add(job);db.commit();job_id=job.id
    with SessionLocal() as db:
        assert claim_one(db)==job_id
    with SessionLocal() as db:
        assert claim_one(db) is None
        job=db.get(ToolExecutionJob,job_id)
        assert job.status=="running"
        assert job.stage=="starting"
        assert job.progress==5
        assert job.attempt_count==1


def test_stale_running_job_is_marked_interrupted_not_requeued():
    from datetime import datetime, timezone, timedelta
    from app.sandbox.queue import recover_stale_jobs
    with SessionLocal() as db:
        user=User(email=f"{uuid4().hex}@example.com",password_hash="test-hash",
                  display_name="Recovery Test",role="user")
        db.add(user);db.commit();db.refresh(user)
        repo=GithubRepository(full_name=f"sample/recovery-{uuid4().hex[:8]}",default_branch="main",is_active=True)
        db.add(repo);db.commit();db.refresh(repo)
        tool=GithubTool(repository_id=repo.id,tool_name="recovery",file_path="recovery.py",
            blob_sha="d"*40,language="python",review_status="approved",enabled=True)
        db.add(tool);db.commit();db.refresh(tool)
        old=datetime.now(timezone.utc)-timedelta(minutes=5)
        job=ToolExecutionJob(owner_id=user.id,tool_id=tool.id,input_json={},status="running",
            stage="running_sandbox",progress=35,started_at=old)
        db.add(job);db.commit();job_id=job.id
        assert recover_stale_jobs(db)==1
        recovered=db.get(ToolExecutionJob,job_id)
        assert recovered.status=="interrupted"
        assert recovered.stage=="interrupted"
        assert recovered.progress==100
        assert recover_stale_jobs(db)==0
        assert claim_one(db) is None
