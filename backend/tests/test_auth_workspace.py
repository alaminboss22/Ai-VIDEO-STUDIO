from uuid import uuid4
from fastapi.testclient import TestClient
from app.database import Base,engine
from app.main import app

Base.metadata.create_all(bind=engine)

def test_register_create_project_and_logout():
    client=TestClient(app)
    email=f"{uuid4().hex}@example.com"
    registered=client.post("/api/auth/register",json={
        "email":email,"password":"a-long-test-password-123","display_name":"Test User"
    })
    assert registered.status_code==201
    body=registered.json()
    assert "password_hash" not in body["user"]
    csrf=body["csrf_token"]
    project=client.post("/api/projects",json={"name":"First Film"},headers={"X-CSRF-Token":csrf})
    assert project.status_code==201
    assert project.json()["name"]=="First Film"
    uploaded=client.post("/api/files/upload",files={"file":("reference.txt",b"story reference","text/plain")},headers={"X-CSRF-Token":csrf})
    assert uploaded.status_code==201
    assert client.get("/api/files").status_code==200
    assert client.get("/api/auth/me").status_code==200
    assert client.get("/api/admin/overview").status_code==403
    assert client.post("/api/auth/logout",headers={"X-CSRF-Token":csrf}).status_code==204
    assert client.get("/api/auth/me").status_code==401

def test_workspace_requires_authentication():
    client=TestClient(app)
    assert client.get("/api/projects").status_code==401

def test_skill_catalogue_and_video_job_request():
    client=TestClient(app)
    email=f"{uuid4().hex}@example.com"
    registered=client.post("/api/auth/register",json={
        "email":email,"password":"a-long-test-password-123","display_name":"Producer"
    })
    assert registered.status_code==201
    csrf=registered.json()["csrf_token"]
    skills=client.get("/api/skills")
    assert skills.status_code==200
    assert isinstance(skills.json(),list)
    created=client.post("/api/video-jobs",json={
        "prompt":"Create a short animated story about a helpful robot.",
        "reasoning_level":"high","model_preference":"auto"
    },headers={"X-CSRF-Token":csrf})
    assert created.status_code==202
    job=created.json()
    assert job["status"]=="awaiting_engine"
    assert job["progress"]==0
    assert job["reasoning_level"]=="high"
    assert len(client.get("/api/video-jobs").json())>=1

def test_video_job_rejects_unknown_skill():
    client=TestClient(app)
    registered=client.post("/api/auth/register",json={
        "email":f"{uuid4().hex}@example.com","password":"a-long-test-password-123","display_name":"Producer"
    })
    csrf=registered.json()["csrf_token"]
    response=client.post("/api/video-jobs",json={
        "prompt":"Create a short animated story about a helpful robot.",
        "skill_id":str(uuid4())
    },headers={"X-CSRF-Token":csrf})
    assert response.status_code==404
