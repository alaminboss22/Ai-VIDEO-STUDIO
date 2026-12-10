"""Persistent image asset generation stage for a validated video production plan."""
import logging
import re
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import VideoJob, ApiProvider, AiModel, MediaAsset, UsageLog, AuditLog, now_utc
from app.provider_crypto import decrypt_secret
from app.settings import settings
from app.video.image_generation import generate_image

log = logging.getLogger("video-images")
MAX_CHARACTER_REFERENCES = 4
MAX_SCENE_IMAGES = 8


def _image_model(db: Session):
    query = (select(AiModel, ApiProvider)
        .join(ApiProvider, AiModel.provider_id == ApiProvider.id)
        .where(AiModel.enabled.is_(True), AiModel.capability == "image",
               ApiProvider.enabled.is_(True),
               ApiProvider.api_key_encrypted.is_not(None),
               ApiProvider.provider.in_(("openai", "google_gemini"))))
    return db.execute(query.order_by(ApiProvider.display_name, AiModel.display_name)).first()


def claim_image_job(db: Session):
    candidate = db.scalar(select(VideoJob).where(VideoJob.status == "queued_images")
                          .order_by(VideoJob.created_at).limit(1))
    if not candidate:
        return None
    result = db.execute(update(VideoJob).where(
        VideoJob.id == candidate.id, VideoJob.status == "queued_images"
    ).values(status="generating_images", stage="character_reference_images",
             progress=65, started_at=now_utc(), finished_at=None, error_message=None))
    if result.rowcount != 1:
        db.rollback()
        return None
    db.commit()
    return candidate.id


def _store_asset(db: Session, job: VideoJob, raw: bytes, mime: str, suffix: str,
                 filename: str, kind: str, index: int):
    root = Path(settings.upload_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    storage_key = uuid4().hex + suffix
    target = root / storage_key
    target.write_bytes(raw)
    asset = MediaAsset(owner_id=job.owner_id, project_id=job.project_id,
        filename=filename[:255], mime_type=mime, storage_key=storage_key,
        size_bytes=len(raw))
    db.add(asset)
    db.flush()
    return {"asset_id": asset.id, "url": f"/api/files/{asset.id}/preview",
            "filename": filename[:255], "mime_type": mime,
            "size_bytes": len(raw), "kind": kind, "index": index}


def _build_image_tasks(plan: dict):
    style = str(plan.get("visual_style", "cinematic animation"))[:500]
    tasks = []
    for i, character in enumerate(plan.get("characters", [])[:MAX_CHARACTER_REFERENCES]):
        appearance = str(character.get("appearance", ""))[:1200]
        name = str(character.get("name", f"Character {i + 1}"))[:100]
        prompt = (f"Create a clean character reference illustration for an original animated film. "
                  f"Visual style: {style}. Character: {name}. Appearance: {appearance}. "
                  "Show one full-body character, centered, clear silhouette, neutral simple background, "
                  "consistent colors and clothing, polished production concept art. No text, no labels, no watermark.")
        tasks.append(("character", i, name, prompt))
    characters = "; ".join(
        f"{c.get('name', 'Character')}: {str(c.get('appearance', ''))[:350]}"
        for c in plan.get("characters", [])[:MAX_CHARACTER_REFERENCES]
    )
    for i, scene in enumerate(plan.get("scenes", [])[:MAX_SCENE_IMAGES]):
        prompt = (f"Create a single cinematic storyboard keyframe for an original animated film. "
                  f"Visual style: {style}. Character continuity reference: {characters or 'Use the scene description only.'}. "
                  f"Scene {i + 1}: {str(scene.get('image_prompt', ''))[:2500]}. "
                  "Use a clear composition, expressive readable action, coherent lighting and environment. "
                  "One frame only, no collage, no captions, no lettering, no watermark.")
        tasks.append(("scene", i, f"Scene {i + 1}", prompt))
    return tasks


def run_one_image_job(db: Session):
    job_id = claim_image_job(db)
    if not job_id:
        return None
    job = db.get(VideoJob, job_id)
    if not job or not isinstance(job.plan_json, dict):
        if job:
            job.status, job.stage, job.progress = "failed", "failed", 100
            job.error_message = "A valid production plan is required before image generation."
            job.finished_at = now_utc()
            db.commit()
        return {"id": job_id, "status": "failed", "stage": "failed", "progress": 100}
    selected = _image_model(db)
    if not selected:
        job.status, job.stage, job.progress = "failed", "failed", 100
        job.error_message = "No enabled image model with a saved API key is configured in Admin."
        job.finished_at = now_utc()
        db.add(AuditLog(actor_user_id=None, action="video_job.images_failed",
            target_type="video_job", target_id=job.id, details_json={"reason": "no_image_model"}))
        db.commit()
        return {"id": job.id, "status": job.status, "stage": job.stage, "progress": job.progress}
    model, provider = selected
    plan = dict(job.plan_json)
    generated = list(plan.get("generated_assets") or [])
    existing = {(item.get("kind"), item.get("index")) for item in generated}
    tasks = [task for task in _build_image_tasks(plan)
             if (task[0], task[1]) not in existing]
    db.add(AuditLog(actor_user_id=None, action="video_job.images_started",
        target_type="video_job", target_id=job.id,
        details_json={"image_count": len(tasks), "model": model.model_key}))
    db.commit()
    try:
        for position, (kind, index, label, prompt) in enumerate(tasks):
            if kind == "character":
                job.stage = "generating_character_references"
            else:
                job.stage = "generating_scene_images"
            job.progress = min(95, 65 + int((position / max(1, len(tasks))) * 28))
            db.commit()
            raw, mime, suffix = generate_image(
                provider.provider, decrypt_secret(provider.api_key_encrypted),
                model.model_key, prompt)
            safe_label = re.sub(r"[^a-zA-Z0-9_-]+", "-", label).strip("-").lower()[:40] or "asset"
            entry = _store_asset(db, job, raw, mime, suffix,
                f"{job.id[:8]}-{kind}-{safe_label}{suffix}", kind, index)
            generated.append(entry)
            plan["generated_assets"] = generated
            job.plan_json = plan
            db.commit()
        job.status, job.stage, job.progress = "images_ready", "image_assets_complete", 100
        job.error_message = None
        job.finished_at = now_utc()
        db.add(UsageLog(user_id=job.owner_id, provider=provider.provider,
            model_key=model.model_key, input_units=0, output_units=0))
        action = "video_job.images_ready"
    except Exception:
        log.exception("video_image_generation_failed job_id=%s", job.id)
        job.status, job.stage, job.progress = "failed", "image_generation_failed", 100
        job.error_message = "Image generation failed. Check the image provider/model configuration and retry."
        job.finished_at = now_utc()
        action = "video_job.images_failed"
    db.add(AuditLog(actor_user_id=None, action=action, target_type="video_job",
        target_id=job.id, details_json={"generated_assets": len(generated)}))
    db.commit()
    return {"id": job.id, "status": job.status, "stage": job.stage,
            "progress": job.progress, "generated_assets": len(generated)}
