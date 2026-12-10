"""Owner-scoped narration and scene dialogue audio generation."""
import logging
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import VideoJob, ApiProvider, AiModel, MediaAsset, UsageLog, AuditLog, now_utc
from app.settings import settings
from app.video.audio_generation import generate_speech

log = logging.getLogger("video-audio")
MAX_AUDIO_SCENES = 8


def _audio_model(db: Session):
    query = (select(AiModel, ApiProvider)
        .join(ApiProvider, AiModel.provider_id == ApiProvider.id)
        .where(AiModel.enabled.is_(True), AiModel.capability == "audio",
               AiModel.model_key == "gemini-3.8-flash-tts",
               ApiProvider.enabled.is_(True), ApiProvider.provider == "google_vertex"))
    return db.execute(query.order_by(ApiProvider.display_name, AiModel.display_name)).first()


def claim_audio_job(db: Session):
    candidate = db.scalar(select(VideoJob).where(VideoJob.status == "queued_audio")
                          .order_by(VideoJob.created_at).limit(1))
    if not candidate:
        return None
    result = db.execute(update(VideoJob).where(
        VideoJob.id == candidate.id, VideoJob.status == "queued_audio"
    ).values(status="generating_audio", stage="generating_voiceover",
             progress=62, started_at=now_utc(), finished_at=None, error_message=None))
    if result.rowcount != 1:
        db.rollback()
        return None
    db.commit()
    return candidate.id


def _audio_tasks(plan: dict):
    tasks = []
    narration = str(plan.get("voiceover") or "").strip()
    if narration:
        tasks.append(("voiceover", 0, narration[:12000],
                      "Warm, expressive narrator. Clear pacing, natural pauses, cinematic storytelling."))
    for index, scene in enumerate((plan.get("scenes") or [])[:MAX_AUDIO_SCENES]):
        dialogue = str(scene.get("dialogue") or "").strip()
        if dialogue:
            tasks.append(("scene_dialogue", index, dialogue[:12000],
                          "Natural character dialogue, expressive but clearly articulated."))
    return tasks


def _store_audio(db: Session, job: VideoJob, raw: bytes, kind: str, index: int):
    root = Path(settings.upload_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    storage_key = uuid4().hex + ".wav"
    (root / storage_key).write_bytes(raw)
    label = "narration" if kind == "voiceover" else f"scene-{index + 1}-dialogue"
    filename = f"{job.id[:8]}-{label}.wav"
    asset = MediaAsset(owner_id=job.owner_id, project_id=job.project_id,
        filename=filename, mime_type="audio/wav", storage_key=storage_key,
        size_bytes=len(raw))
    db.add(asset)
    db.flush()
    return {"asset_id": asset.id, "url": f"/api/files/{asset.id}/audio",
            "filename": filename, "mime_type": "audio/wav",
            "size_bytes": len(raw), "kind": kind, "index": index}


def run_one_audio_job(db: Session):
    job_id = claim_audio_job(db)
    if not job_id:
        return None
    job = db.get(VideoJob, job_id)
    if not job or not isinstance(job.plan_json, dict):
        if job:
            job.status, job.stage, job.progress = "failed", "failed", 100
            job.error_message = "A valid production plan is required before audio generation."
            job.finished_at = now_utc()
            db.commit()
        return {"id": job_id, "status": "failed", "stage": "failed", "progress": 100}
    selected = _audio_model(db)
    if not selected:
        job.status, job.stage, job.progress = "failed", "audio_generation_failed", 100
        job.error_message = "No enabled Gemini 3.8 TTS audio model is configured in Admin."
        job.finished_at = now_utc()
        db.add(AuditLog(actor_user_id=None, action="video_job.audio_failed",
            target_type="video_job", target_id=job.id, details_json={"reason": "no_audio_model"}))
        db.commit()
        return {"id": job.id, "status": job.status, "stage": job.stage, "progress": job.progress}

    model, provider = selected
    plan = dict(job.plan_json)
    generated = list(plan.get("generated_assets") or [])
    completed = {(item.get("kind"), item.get("index")) for item in generated
                 if item.get("kind") in {"voiceover", "scene_dialogue"}}
    tasks = [task for task in _audio_tasks(plan) if (task[0], task[1]) not in completed]
    if not tasks:
        job.status, job.stage, job.progress = "failed", "audio_generation_failed", 100
        job.error_message = "The production plan has no narration or scene dialogue to synthesize."
        job.finished_at = now_utc()
        db.commit()
        return {"id": job.id, "status": job.status, "stage": job.stage, "progress": job.progress}

    db.add(AuditLog(actor_user_id=None, action="video_job.audio_started",
        target_type="video_job", target_id=job.id,
        details_json={"audio_count": len(tasks), "model": model.model_key}))
    db.commit()
    try:
        for position, (kind, index, text, style) in enumerate(tasks):
            job.stage = "generating_voiceover" if kind == "voiceover" else f"generating_dialogue_scene_{index + 1}"
            job.progress = min(96, 62 + int(position / max(1, len(tasks)) * 32))
            db.commit()
            raw = generate_speech(settings.google_cloud_project, settings.google_cloud_location,
                model.model_key, text, voice="Kore", style=style)
            entry = _store_audio(db, job, raw, kind, index)
            generated.append(entry)
            plan["generated_assets"] = generated
            job.plan_json = plan
            db.commit()
        job.status, job.stage, job.progress = "audio_ready", "audio_assets_complete", 100
        job.error_message = None
        job.finished_at = now_utc()
        db.add(UsageLog(user_id=job.owner_id, provider=provider.provider,
            model_key=model.model_key, input_units=0, output_units=0))
        action = "video_job.audio_ready"
    except Exception:
        log.exception("video_audio_generation_failed job_id=%s", job.id)
        job.status, job.stage, job.progress = "failed", "audio_generation_failed", 100
        job.error_message = "Audio generation failed. Check Google Cloud ADC, project access and TTS model configuration."
        job.finished_at = now_utc()
        action = "video_job.audio_failed"
    db.add(AuditLog(actor_user_id=None, action=action, target_type="video_job",
        target_id=job.id, details_json={"generated_audio_assets": len([
            item for item in generated if item.get("kind") in {"voiceover", "scene_dialogue"}])}))
    db.commit()
    return {"id": job.id, "status": job.status, "stage": job.stage,
            "progress": job.progress, "generated_audio": len([
                item for item in generated if item.get("kind") in {"voiceover", "scene_dialogue"}])}
