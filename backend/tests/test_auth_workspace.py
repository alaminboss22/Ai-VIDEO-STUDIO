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
    assert job["status"]=="queued"
    assert job["stage"]=="queued"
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

def test_agent_respond_uses_enabled_admin_model(monkeypatch):
    from app.database import SessionLocal
    from app.models import ApiProvider,AiModel,Conversation
    from app.agent import runtime
    from app.agent.runtime import GenerationResult
    from app.provider_crypto import decrypt_secret
    from app import provider_crypto
    monkeypatch.setattr(provider_crypto,"decrypt_secret",lambda value:"test-api-key")
    monkeypatch.setattr(runtime,"generate_text",lambda provider,key,model,messages,reasoning:
        GenerationResult("Storyboard ready.",provider,model,10,5))
    client=TestClient(app)
    registered=client.post("/api/auth/register",json={
        "email":f"{uuid4().hex}@example.com","password":"a-long-test-password-123","display_name":"Director"
    })
    assert registered.status_code==201
    csrf=registered.json()["csrf_token"]
    conversation=client.post("/api/conversations",json={"title":"Film plan"},
                             headers={"X-CSRF-Token":csrf})
    assert conversation.status_code==201
    with SessionLocal() as db:
        provider=ApiProvider(provider="openai",display_name="OpenAI",
            api_key_encrypted="encrypted-test",api_key_masked="••••1234",enabled=True)
        db.add(provider);db.commit();db.refresh(provider)
        model=AiModel(provider_id=provider.id,model_key="gpt-test",
            display_name="Test GPT",capability="text",enabled=True)
        db.add(model);db.commit();db.refresh(model)
        model_id=model.id
    response=client.post("/api/agent/respond",json={
        "conversation_id":conversation.json()["id"],
        "prompt":"Make a short animation about a tiny moon.",
        "model_preference":model_id,"reasoning_level":"high"
    },headers={"X-CSRF-Token":csrf})
    assert response.status_code==200,response.text
    assert response.json()["message"]["content"]=="Storyboard ready."
    assert response.json()["provider"]=="openai"
    assert "api_key" not in response.text.lower()


def test_video_image_generation_queue_is_owner_scoped():
    from app.database import SessionLocal
    from app.models import VideoJob
    client=TestClient(app)
    registered=client.post("/api/auth/register",json={
        "email":f"{uuid4().hex}@example.com","password":"a-long-test-password-123","display_name":"Image Producer"
    })
    assert registered.status_code==201
    user_id=registered.json()["user"]["id"]
    csrf=registered.json()["csrf_token"]
    with SessionLocal() as db:
        job=VideoJob(owner_id=user_id,prompt="A little robot visits a forest.",
            status="plan_ready",stage="preproduction_complete",progress=60,
            plan_json={"title":"Forest Robot","characters":[],"scenes":[]})
        db.add(job);db.commit();db.refresh(job)
        job_id=job.id
    queued=client.post(f"/api/video-jobs/{job_id}/generate-images",json={},
        headers={"X-CSRF-Token":csrf})
    assert queued.status_code==202,queued.text
    assert queued.json()["status"]=="queued_images"
    again=client.post(f"/api/video-jobs/{job_id}/generate-images",json={},
        headers={"X-CSRF-Token":csrf})
    assert again.status_code==409
    other=TestClient(app)
    other_user=other.post("/api/auth/register",json={
        "email":f"{uuid4().hex}@example.com","password":"a-long-test-password-123","display_name":"Other User"
    })
    foreign=other.post(f"/api/video-jobs/{job_id}/generate-images",json={},
        headers={"X-CSRF-Token":other_user.json()["csrf_token"]})
    assert foreign.status_code==404


def test_video_clip_generation_queue_is_owner_scoped():
    from app.database import SessionLocal
    from app.models import VideoJob
    client=TestClient(app)
    registered=client.post("/api/auth/register",json={
        "email":f"{uuid4().hex}@example.com","password":"a-long-test-password-123","display_name":"Clip Producer"
    })
    assert registered.status_code==201
    user_id=registered.json()["user"]["id"]
    csrf=registered.json()["csrf_token"]
    with SessionLocal() as db:
        job=VideoJob(owner_id=user_id,prompt="A little robot explores a forest.",
            status="images_ready",stage="image_assets_complete",progress=100,
            plan_json={"title":"Forest Robot","scenes":[{"video_prompt":"Robot walks forward"}],
                "generated_assets":[{"kind":"scene","index":0,"asset_id":str(uuid4())}]})
        db.add(job);db.commit();db.refresh(job)
        job_id=job.id
    queued=client.post(f"/api/video-jobs/{job_id}/generate-video",json={},
        headers={"X-CSRF-Token":csrf})
    assert queued.status_code==202,queued.text
    assert queued.json()["status"]=="queued_video"
    again=client.post(f"/api/video-jobs/{job_id}/generate-video",json={},
        headers={"X-CSRF-Token":csrf})
    assert again.status_code==409
    other=TestClient(app)
    other_user=other.post("/api/auth/register",json={
        "email":f"{uuid4().hex}@example.com","password":"a-long-test-password-123","display_name":"Other User"
    })
    foreign=other.post(f"/api/video-jobs/{job_id}/generate-video",json={},
        headers={"X-CSRF-Token":other_user.json()["csrf_token"]})
    assert foreign.status_code==404


def test_audio_generation_queue_is_owner_scoped():
    from app.database import SessionLocal
    from app.models import VideoJob
    client=TestClient(app)
    registered=client.post("/api/auth/register",json={
        "email":f"{uuid4().hex}@example.com","password":"a-long-test-password-123","display_name":"Audio Producer"
    })
    assert registered.status_code==201
    user_id=registered.json()["user"]["id"]
    csrf=registered.json()["csrf_token"]
    with SessionLocal() as db:
        job=VideoJob(owner_id=user_id,prompt="A short story with narration and dialogue.",
            status="plan_ready",stage="preproduction_complete",progress=60,
            plan_json={"title":"Audio Test","voiceover":"Once upon a time.",
                "scenes":[{"dialogue":"Hello there."}]})
        db.add(job);db.commit();db.refresh(job)
        job_id=job.id
    queued=client.post(f"/api/video-jobs/{job_id}/generate-audio",json={},
        headers={"X-CSRF-Token":csrf})
    assert queued.status_code==202,queued.text
    assert queued.json()["status"]=="queued_audio"
    again=client.post(f"/api/video-jobs/{job_id}/generate-audio",json={},
        headers={"X-CSRF-Token":csrf})
    assert again.status_code==409
    other=TestClient(app)
    other_user=other.post("/api/auth/register",json={
        "email":f"{uuid4().hex}@example.com","password":"a-long-test-password-123","display_name":"Other Audio User"
    })
    foreign=other.post(f"/api/video-jobs/{job_id}/generate-audio",json={},
        headers={"X-CSRF-Token":other_user.json()["csrf_token"]})
    assert foreign.status_code==404


def test_final_render_queue_is_owner_scoped():
    from app.database import SessionLocal
    from app.models import VideoJob
    client=TestClient(app)
    registered=client.post("/api/auth/register",json={
        "email":f"{uuid4().hex}@example.com","password":"a-long-test-password-123","display_name":"Render Producer"
    })
    assert registered.status_code==201
    user_id=registered.json()["user"]["id"]
    csrf=registered.json()["csrf_token"]
    with SessionLocal() as db:
        job=VideoJob(owner_id=user_id,prompt="A short animation.",status="videos_ready",
            stage="scene_clips_complete",progress=100,
            plan_json={"title":"Render Test","scenes":[{}],
                "generated_assets":[{"kind":"scene_video","index":0,"asset_id":str(uuid4())}]})
        db.add(job);db.commit();db.refresh(job)
        job_id=job.id
    queued=client.post(f"/api/video-jobs/{job_id}/render",json={},
        headers={"X-CSRF-Token":csrf})
    assert queued.status_code==202,queued.text
    assert queued.json()["status"]=="queued_render"
    again=client.post(f"/api/video-jobs/{job_id}/render",json={},
        headers={"X-CSRF-Token":csrf})
    assert again.status_code==409
    other=TestClient(app)
    other_user=other.post("/api/auth/register",json={
        "email":f"{uuid4().hex}@example.com","password":"a-long-test-password-123","display_name":"Other Render User"
    })
    foreign=other.post(f"/api/video-jobs/{job_id}/render",json={},
        headers={"X-CSRF-Token":other_user.json()["csrf_token"]})
    assert foreign.status_code==404
