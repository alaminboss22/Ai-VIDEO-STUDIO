"""Character-specific dialogue synthesis and estimated lip-sync timing."""
import logging
import wave
from io import BytesIO
from pathlib import Path
from uuid import uuid4
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from app.models import VideoJob, ApiProvider, AiModel, MediaAsset, UsageLog, AuditLog, now_utc
from app.settings import settings
from app.video.audio_generation import generate_speech, VOICE_NAMES
from app.video.forced_alignment import align_wav_transcript
from app.video.visemes import build_viseme_events

log = logging.getLogger("video-audio")
MAX_AUDIO_SCENES = 8
DEFAULT_VOICES = ("Kore", "Puck", "Aoede", "Charon", "Leda", "Fenrir", "Zephyr", "Orus")


def _audio_model(db: Session):
    query = (select(AiModel, ApiProvider).join(ApiProvider, AiModel.provider_id == ApiProvider.id)
        .where(AiModel.enabled.is_(True), AiModel.capability == "audio",
               AiModel.model_key == "gemini-3.8-flash-tts",
               ApiProvider.enabled.is_(True), ApiProvider.provider == "google_vertex"))
    return db.execute(query.order_by(ApiProvider.display_name, AiModel.display_name)).first()


def claim_audio_job(db: Session):
    candidate = db.scalar(select(VideoJob).where(VideoJob.status == "queued_audio").order_by(VideoJob.created_at).limit(1))
    if not candidate:
        return None
    result = db.execute(update(VideoJob).where(VideoJob.id == candidate.id, VideoJob.status == "queued_audio")
        .values(status="generating_audio", stage="generating_character_voices", progress=62,
                started_at=now_utc(), finished_at=None, error_message=None))
    if result.rowcount != 1:
        db.rollback()
        return None
    db.commit()
    return candidate.id


def _voice_profiles(plan: dict):
    profiles = {}
    for index, character in enumerate(plan.get("characters") or []):
        if not isinstance(character, dict):
            continue
        name = str(character.get("name") or "").strip()[:80]
        if not name:
            continue
        requested = str(character.get("voice_id") or "").strip()
        voice = requested if requested in VOICE_NAMES else DEFAULT_VOICES[index % len(DEFAULT_VOICES)]
        description = str(character.get("voice") or "Natural, expressive character voice")[:250]
        profiles[name.casefold()] = {"speaker": name, "voice": voice,
            "style": ("Character voice direction: " + description + ". Speak naturally with clear articulation.")[:500]}
    return profiles


def _dialogue_tasks(plan: dict):
    profiles = _voice_profiles(plan)
    tasks = []
    for scene_index, scene in enumerate((plan.get("scenes") or [])[:MAX_AUDIO_SCENES]):
        lines = scene.get("dialogue_lines") or []
        if not lines and str(scene.get("dialogue") or "").strip():
            profile = next(iter(profiles.values()), {"speaker": "Narrator", "voice": "Kore",
                "style": "Natural, expressive character dialogue."})
            lines = [{"speaker": profile["speaker"], "text": scene["dialogue"], "emotion": "natural"}]
        for line_index, line in enumerate(lines[:20]):
            if not isinstance(line, dict):
                continue
            text = str(line.get("text") or "").strip()[:3000]
            if not text:
                continue
            requested = str(line.get("speaker") or "").strip()[:80]
            profile = profiles.get(requested.casefold())
            if not profile:
                profile = next(iter(profiles.values()), {"speaker": requested or "Narrator",
                    "voice": "Kore", "style": "Natural, expressive character dialogue."})
            emotion = str(line.get("emotion") or "natural")[:80]
            tasks.append({"kind": "scene_dialogue_line", "index": scene_index,
                "line_index": line_index, "text": text, "speaker": profile["speaker"],
                "voice": profile["voice"], "style": (profile["style"] + " Emotional delivery: " + emotion)[:500]})
    return tasks


def _estimate_word_timings(text: str, duration: float):
    words = text.split()
    if not words or duration <= 0:
        return []
    weights = [max(1, sum(ch.isalnum() for ch in word)) for word in words]
    total, cursor, result = sum(weights), 0.0, []
    for word, weight in zip(words, weights):
        start = cursor
        cursor += duration * weight / total
        result.append({"word": word, "start_seconds": round(start, 3),
                       "end_seconds": round(cursor, 3), "timing_type": "estimated"})
    return result


def _audio_duration(raw: bytes):
    with wave.open(BytesIO(raw), "rb") as audio:
        return audio.getnframes() / audio.getframerate()


def _store_audio(db: Session, job: VideoJob, raw: bytes, task: dict):
    root = Path(settings.upload_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    storage_key = uuid4().hex + ".wav"
    (root / storage_key).write_bytes(raw)
    kind, index = task["kind"], task["index"]
    filename = (f"{job.id[:8]}-narration.wav" if kind == "voiceover" else
                f"{job.id[:8]}-scene-{index + 1}-line-{task['line_index'] + 1}.wav")
    asset = MediaAsset(owner_id=job.owner_id, project_id=job.project_id, filename=filename,
        mime_type="audio/wav", storage_key=storage_key, size_bytes=len(raw))
    db.add(asset)
    db.flush()
    entry = {"asset_id": asset.id, "url": f"/api/files/{asset.id}/audio", "filename": filename,
        "mime_type": "audio/wav", "size_bytes": len(raw), "kind": kind, "index": index}
    duration = _audio_duration(raw)
    estimated = _estimate_word_timings(task["text"], duration)
    aligned = align_wav_transcript(raw, task["text"], settings.forced_alignment_language,
        enabled=settings.forced_alignment_enabled)
    entry.update({"transcript": task["text"], "duration_seconds": round(duration, 3),
        "word_timings": aligned or estimated,
        "timing_type": "forced_alignment" if aligned else "estimated_duration_weighted"})
    if kind != "voiceover":
        viseme_events = build_viseme_events(entry["word_timings"], task["speaker"])
        entry.update({"line_index": task["line_index"], "speaker": task["speaker"],
            "voice": task["voice"], "lip_sync_status": "viseme_events_prepared_not_animated",
            "viseme_events": viseme_events})
    return entry


def _audio_tasks(plan: dict):
    tasks = []
    narration = str(plan.get("voiceover") or "").strip()
    if narration:
        tasks.append({"kind": "voiceover", "index": 0, "text": narration[:12000],
            "voice": "Kore", "style": "Warm, expressive narrator. Clear pacing, natural pauses, cinematic storytelling."})
    tasks.extend(_dialogue_tasks(plan))
    return tasks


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
        db.add(AuditLog(actor_user_id=None, action="video_job.audio_failed", target_type="video_job",
            target_id=job.id, details_json={"reason": "no_audio_model"}))
        db.commit()
        return {"id": job.id, "status": job.status, "stage": job.stage, "progress": job.progress}
    model, provider = selected
    plan = dict(job.plan_json)
    generated = list(plan.get("generated_assets") or [])
    completed = {(a.get("kind"), a.get("index"), a.get("line_index")) for a in generated
                 if a.get("kind") in {"voiceover", "scene_dialogue_line"}}
    tasks = [t for t in _audio_tasks(plan) if (t["kind"], t["index"], t.get("line_index")) not in completed]
    if not tasks:
        job.status, job.stage, job.progress = "failed", "audio_generation_failed", 100
        job.error_message = "The production plan has no new narration or dialogue to synthesize."
        job.finished_at = now_utc()
        db.commit()
        return {"id": job.id, "status": job.status, "stage": job.stage, "progress": job.progress}
    db.add(AuditLog(actor_user_id=None, action="video_job.audio_started", target_type="video_job",
        target_id=job.id, details_json={"audio_count": len(tasks), "model": model.model_key}))
    db.commit()
    try:
        for position, task in enumerate(tasks):
            job.stage = "generating_voiceover" if task["kind"] == "voiceover" else "generating_character_dialogue"
            job.progress = min(96, 62 + int(position / max(1, len(tasks)) * 32))
            db.commit()
            raw = generate_speech(settings.google_cloud_project, settings.google_cloud_location,
                model.model_key, task["text"], voice=task["voice"], style=task["style"])
            generated.append(_store_audio(db, job, raw, task))
            plan["generated_assets"] = generated
            speech_assets = [a for a in generated if a.get("kind") in {"voiceover", "scene_dialogue_line"}]
            timing_types = {a.get("timing_type", "estimated_duration_weighted") for a in speech_assets}
            package_timing = next(iter(timing_types)) if len(timing_types) == 1 else "mixed"
            plan["lip_sync_package"] = {"status": "viseme_events_prepared_not_animated",
                "timing_type": package_timing,
                "forced_alignment_enabled": settings.forced_alignment_enabled,
                "dialogue_assets": [{"asset_id": a["asset_id"], "scene_index": a["index"],
                    "line_index": a.get("line_index"), "speaker": a.get("speaker"),
                    "timing_type": a.get("timing_type", "estimated_duration_weighted"),
                    "word_timings": a.get("word_timings", []),
                    "viseme_events": a.get("viseme_events", [])}
                    for a in generated if a.get("kind") == "scene_dialogue_line"],
                "viseme_timing_type": "estimated_grapheme_from_word_timing",
                "animation_status": "events_prepared_not_rendered"}
            job.plan_json = plan
            db.commit()
        job.status, job.stage, job.progress = "audio_ready", "character_voice_and_timing_ready", 100
        job.error_message = None
        job.finished_at = now_utc()
        db.add(UsageLog(user_id=job.owner_id, provider=provider.provider, model_key=model.model_key,
            input_units=0, output_units=0))
        action = "video_job.character_audio_ready"
    except Exception:
        log.exception("video_audio_generation_failed job_id=%s", job.id)
        job.status, job.stage, job.progress = "failed", "audio_generation_failed", 100
        job.error_message = "Audio generation failed. Check Google Cloud ADC, project access and TTS model configuration."
        job.finished_at = now_utc()
        action = "video_job.audio_failed"
    db.add(AuditLog(actor_user_id=None, action=action, target_type="video_job", target_id=job.id,
        details_json={"generated_audio_assets": len(generated)}))
    db.commit()
    return {"id": job.id, "status": job.status, "stage": job.stage,
            "progress": job.progress, "generated_audio": len(generated)}
