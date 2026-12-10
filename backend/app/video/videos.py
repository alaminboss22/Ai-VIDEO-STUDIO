"""Owner-scoped scene clip generation stage using saved storyboard keyframes."""
import logging
import re
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import VideoJob, ApiProvider, AiModel, MediaAsset, UsageLog, AuditLog, now_utc
from app.provider_crypto import decrypt_secret
from app.settings import settings
from app.video.video_generation import generate_video

log = logging.getLogger("video-clips")
MAX_SCENE_CLIPS = 6


def _video_model(db: Session):
    query = (select(AiModel, ApiProvider)
        .join(ApiProvider, AiModel.provider_id == ApiProvider.id)
        .where(AiModel.enabled.is_(True), AiModel.capability == "video",
               ApiProvider.enabled.is_(True), ApiProvider.api_key_encrypted.is_not(None),
               ApiProvider.provider == "google_gemini",
               AiModel.model_key == "gemini-omni-1.2-flash"))
    return db.execute(query.order_by(ApiProvider.display_name, AiModel.display_name)).first()


def claim_video_job(db: Session):
    candidate = db.scalar(select(VideoJob).where(VideoJob.status == "queued_video")
                          .order_by(VideoJob.created_at).limit(1))
    if not candidate:
        return None
    result = db.execute(update(VideoJob).where(
        VideoJob.id == candidate.id, VideoJob.status == "queued_video"
    ).values(status="generating_video", stage="generating_scene_clips",
             progress=70, started_at=now_utc(), finished_at=None, error_message=None))
    if result.rowcount != 1:
        db.rollback()
        return None
    db.commit()
    return candidate.id


def _store_video(db: Session, job: VideoJob, raw: bytes, index: int):
    root = Path(settings.upload_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    storage_key = uuid4().hex + ".mp4"
    (root / storage_key).write_bytes(raw)
    filename = f"{job.id[:8]}-scene-{index + 1}.mp4"
    asset = MediaAsset(owner_id=job.owner_id, project_id=job.project_id,
        filename=filename, mime_type="video/mp4", storage_key=storage_key,
        size_bytes=len(raw))
    db.add(asset)
    db.flush()
    return {"asset_id": asset.id, "url": f"/api/files/{asset.id}/video",
            "filename": filename, "mime_type": "video/mp4",
            "size_bytes": len(raw), "kind": "scene_video", "index": index}


def _clip_tasks(plan: dict):
    scenes = plan.get("scenes") or []
    assets = plan.get("generated_assets") or []
    refs = {item.get("index"): item for item in assets if item.get("kind") == "scene"}
    tasks = []
    for index, scene in enumerate(scenes[:MAX_SCENE_CLIPS]):
        reference = refs.get(index)
        if reference:
            tasks.append((index, scene, reference))
    return tasks


def run_one_video_clip_job(db: Session):
    job_id = claim_video_job(db)
    if not job_id:
        return None
    job = db.get(VideoJob, job_id)
    if not job or not isinstance(job.plan_json, dict):
        if job:
            job.status, job.stage, job.progress = "failed", "failed", 100
            job.error_message = "A valid production plan is required before video generation."
            job.finished_at = now_utc()
            db.commit()
        return {"id": job_id, "status": "failed", "stage": "failed", "progress": 100}

    selected = _video_model(db)
    if not selected:
        job.status, job.stage, job.progress = "failed", "failed", 100
        job.error_message = "No enabled Gemini Omni video model with a saved API key is configured in Admin."
        job.finished_at = now_utc()
        db.add(AuditLog(actor_user_id=None, action="video_job.clips_failed",
            target_type="video_job", target_id=job.id, details_json={"reason": "no_video_model"}))
        db.commit()
        return {"id": job.id, "status": job.status, "stage": job.stage, "progress": job.progress}

    model, provider = selected
    plan = dict(job.plan_json)
    generated = list(plan.get("generated_assets") or [])
    completed = {item.get("index") for item in generated if item.get("kind") == "scene_video"}
    tasks = [task for task in _clip_tasks(plan) if task[0] not in completed]
    if not tasks:
        job.status, job.stage, job.progress = "failed", "video_generation_failed", 100
        job.error_message = "No generated scene keyframes are available. Generate scene images first."
        job.finished_at = now_utc()
        db.commit()
        return {"id": job.id, "status": job.status, "stage": job.stage, "progress": job.progress}

    db.add(AuditLog(actor_user_id=None, action="video_job.clips_started",
        target_type="video_job", target_id=job.id,
        details_json={"clip_count": len(tasks), "model": model.model_key}))
    db.commit()
    try:
        for position, (index, scene, reference) in enumerate(tasks):
            image_asset = db.scalar(select(MediaAsset).where(
                MediaAsset.id == reference.get("asset_id"), MediaAsset.owner_id == job.owner_id))
            if not image_asset or not image_asset.mime_type.startswith("image/"):
                raise ValueError("Scene reference image is missing or not owned by this user.")
            image_path = Path(settings.upload_dir).resolve() / image_asset.storage_key
            if not image_path.is_file():
                raise ValueError("Scene reference image file is missing.")
            image_bytes = image_path.read_bytes()
            prompt = (
                "Animate this supplied storyboard frame into one coherent cinematic shot. "
                "Preserve the subject identity, clothing, art direction, environment and color palette. "
                f"Scene action: {str(scene.get('video_prompt', ''))[:3000]}. "
                f"Camera: {str(scene.get('camera', ''))[:600]}. "
                "Natural continuous motion, stable anatomy, no cuts, no text, no watermark."
            )
            job.stage = f"generating_scene_{index + 1}"
            job.progress = min(96, 70 + int(position / max(1, len(tasks)) * 24))
            db.commit()
            raw = generate_video(
                decrypt_secret(provider.api_key_encrypted), model.model_key, prompt,
                image_bytes, image_asset.mime_type,
                aspect_ratio=plan.get("aspect_ratio", "9:16"),
                duration_seconds=8,
            )
            entry = _store_video(db, job, raw, index)
            generated.append(entry)
            plan["generated_assets"] = generated
            job.plan_json = plan
            db.commit()

        job.status, job.stage, job.progress = "videos_ready", "scene_clips_complete", 100
        job.error_message = None
        job.finished_at = now_utc()
        job.output_url = next((item["url"] for item in generated if item.get("kind") == "scene_video"), None)
        db.add(UsageLog(user_id=job.owner_id, provider=provider.provider,
            model_key=model.model_key, input_units=0, output_units=0))
        action = "video_job.clips_ready"
    except Exception:
        log.exception("video_clip_generation_failed job_id=%s", job.id)
        job.status, job.stage, job.progress = "failed", "video_generation_failed", 100
        job.error_message = "Video clip generation failed. Check the configured Gemini video model access and retry."
        job.finished_at = now_utc()
        action = "video_job.clips_failed"
    db.add(AuditLog(actor_user_id=None, action=action, target_type="video_job",
        target_id=job.id, details_json={"generated_clips": len([item for item in generated if item.get("kind") == "scene_video"])}))
    db.commit()
    return {"id": job.id, "status": job.status, "stage": job.stage,
            "progress": job.progress, "generated_clips": len([a for a in generated if a.get("kind") == "scene_video"])}
