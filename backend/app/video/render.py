"""FFmpeg timeline assembly, dialogue placement and final MP4 export."""
import logging
import shutil
import subprocess
import tempfile
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import VideoJob, MediaAsset, AuditLog, UsageLog, now_utc
from app.settings import settings
from app.video.subtitles import build_subtitle_cues, render_srt, render_vtt
from app.video.mouth_animation import build_mouth_overlay_specs

log = logging.getLogger("video-render")
MAX_RENDER_CLIPS = 6
MAX_RENDER_SECONDS = 180


class RenderError(Exception):
    pass


def _tool(name):
    value = shutil.which(name)
    if not value:
        raise RenderError(f"{name} is not installed on the video worker.")
    return value


def _asset_path(root: Path, asset: MediaAsset):
    path = (root / asset.storage_key).resolve()
    if path.parent != root or not path.is_file():
        raise RenderError("A required private media asset is missing.")
    return path


def _probe_duration(ffprobe, path: Path, max_seconds: float = MAX_RENDER_SECONDS):
    result = subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, timeout=30, check=False)
    if result.returncode != 0:
        raise RenderError("FFprobe could not inspect a generated media asset.")
    try:
        duration = float(result.stdout.strip())
    except (TypeError, ValueError) as exc:
        raise RenderError("A generated media asset has an invalid duration.") from exc
    if not 0.05 < duration <= max_seconds:
        raise RenderError("A generated media asset duration is outside the supported range.")
    return duration


def _timeline_audio(assets, scene_durations):
    dialogue = sorted((a for a in assets if a.get("kind") in {"scene_dialogue_line", "scene_dialogue"}),
                      key=lambda a: (int(a.get("index", 0)), int(a.get("line_index", 0))))
    offsets = []
    scene_start = 0.0
    current_scene = -1
    line_cursor = 0.0
    for item in dialogue:
        scene = max(0, min(len(scene_durations) - 1, int(item.get("index", 0))))
        if scene != current_scene:
            current_scene = scene
            scene_start = sum(scene_durations[:scene])
            line_cursor = 0.0
        offsets.append((item, scene_start + (line_cursor if item.get("kind") == "scene_dialogue_line" else 0.0)))
        if item.get("kind") == "scene_dialogue_line":
            line_cursor += max(0.0, float(item.get("duration_seconds") or 0.0))
    return offsets


def claim_render_job(db: Session):
    candidate = db.scalar(select(VideoJob).where(VideoJob.status == "queued_render")
                          .order_by(VideoJob.created_at).limit(1))
    if not candidate:
        return None
    result = db.execute(update(VideoJob).where(
        VideoJob.id == candidate.id, VideoJob.status == "queued_render"
    ).values(status="rendering", stage="assembling_timeline", progress=82,
             started_at=now_utc(), finished_at=None, error_message=None))
    if result.rowcount != 1:
        db.rollback()
        return None
    db.commit()
    return candidate.id


def render_video_job(db: Session):
    job_id = claim_render_job(db)
    if not job_id:
        return None
    job = db.get(VideoJob, job_id)
    if not job or not isinstance(job.plan_json, dict):
        if job:
            job.status, job.stage, job.progress = "failed", "render_failed", 100
            job.error_message = "A valid production plan is required before final rendering."
            job.finished_at = now_utc()
            db.commit()
        return {"id": job_id, "status": "failed", "stage": "render_failed", "progress": 100}

    plan = dict(job.plan_json)
    assets = list(plan.get("generated_assets") or [])
    clips = sorted((a for a in assets if a.get("kind") == "scene_video"),
                   key=lambda a: int(a.get("index", 0)))[:MAX_RENDER_CLIPS]
    if not clips:
        job.status, job.stage, job.progress = "failed", "render_failed", 100
        job.error_message = "Generate scene video clips before final export."
        job.finished_at = now_utc()
        db.commit()
        return {"id": job.id, "status": job.status, "stage": job.stage, "progress": 100}

    try:
        ffmpeg, ffprobe = _tool("ffmpeg"), _tool("ffprobe")
        root = Path(settings.upload_dir).resolve()
        root.mkdir(parents=True, exist_ok=True)
        video_rows = []
        for item in clips:
            asset = db.scalar(select(MediaAsset).where(
                MediaAsset.id == item.get("asset_id"), MediaAsset.owner_id == job.owner_id))
            if not asset or asset.mime_type != "video/mp4":
                raise RenderError("A scene video is missing or is not owned by this user.")
            path = _asset_path(root, asset)
            video_rows.append((item, path, _probe_duration(ffprobe, path)))
        scene_durations = [row[2] for row in video_rows]
        total_video = sum(scene_durations)
        mouth_specs = build_mouth_overlay_specs(
            assets, scene_durations, plan.get("character_mouth_rigs") or []
        )[:400]
        if total_video > MAX_RENDER_SECONDS:
            raise RenderError("The assembled video exceeds the 180-second render limit.")

        audio_rows = []
        for item in assets:
            if item.get("kind") not in {"voiceover", "scene_dialogue", "scene_dialogue_line", "background_music", "music"}:
                continue
            asset = db.scalar(select(MediaAsset).where(
                MediaAsset.id == item.get("asset_id"), MediaAsset.owner_id == job.owner_id))
            if not asset or not asset.mime_type.startswith("audio/"):
                continue
            path = _asset_path(root, asset)
            duration = _probe_duration(ffprobe, path, 3600 if item.get("kind") in {"background_music", "music"} else MAX_RENDER_SECONDS)
            audio_rows.append((item, path, duration))
        audio_lookup = {item.get("asset_id"): (path, duration)
                        for item, path, duration in audio_rows}
        dialogue_offsets = _timeline_audio(assets, scene_durations)
        subtitle_cues = build_subtitle_cues(assets, scene_durations)
        srt_text = render_srt(subtitle_cues)
        vtt_text = render_vtt(subtitle_cues)
        aspect = plan.get("aspect_ratio", "9:16")
        width, height = (1280, 720) if aspect == "16:9" else (720, 1280)

        with tempfile.TemporaryDirectory(prefix="vax-render-") as temp_dir:
            temp = Path(temp_dir)
            output = temp / "final.mp4"
            inputs = []
            for _item, path, _duration in video_rows:
                inputs += ["-i", str(path)]
            audio_input_indices = {}
            for item, path, duration in audio_rows:
                if item.get("kind") in {"background_music", "music"}:
                    inputs += ["-stream_loop", "-1", "-i", str(path)]
                else:
                    inputs += ["-i", str(path)]
                audio_input_indices[item.get("asset_id")] = len(video_rows) + len(audio_input_indices)

            mouth_input_indices = []
            for spec in mouth_specs:
                sprite = db.scalar(select(MediaAsset).where(
                    MediaAsset.id == spec["asset_id"], MediaAsset.owner_id == job.owner_id))
                if not sprite or sprite.mime_type != "image/png":
                    raise RenderError("A configured character mouth sprite is missing or invalid.")
                sprite_path = _asset_path(root, sprite)
                mouth_input_indices.append(len(video_rows) + len(audio_rows) + len(mouth_input_indices))
                inputs += ["-loop", "1", "-framerate", "30", "-i", str(sprite_path)]

            subtitle_input_index = None
            if srt_text:
                subtitle_path = temp / "captions.srt"
                subtitle_path.write_text(srt_text, encoding="utf-8")
                subtitle_input_index = len(video_rows) + len(audio_rows)
                inputs += ["-f", "srt", "-i", str(subtitle_path)]

            filters = []
            video_labels = []
            for index in range(len(video_rows)):
                label = f"v{index}"
                filters.append(
                    f"[{index}:v:0]scale={width}:{height}:force_original_aspect_ratio=decrease,"
                    f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,"
                    f"format=yuv420p,setpts=PTS-STARTPTS[{label}]")
                video_labels.append(f"[{label}]")
            filters.append("".join(video_labels) +
                           f"concat=n={len(video_labels)}:v=1:a=0[vout]")
            final_video_label = "vout"
            for position, (spec, input_index) in enumerate(zip(mouth_specs, mouth_input_indices)):
                sprite_label = f"mouthsrc{position}"
                output_label = f"mouthout{position}"
                sprite_width = max(2, int(width * spec["width"]))
                sprite_height = max(2, int(height * spec["height"]))
                filters.append(f"[{input_index}:v:0]scale={sprite_width}:{sprite_height},format=rgba[{sprite_label}]")
                start, end = spec["start"], spec["end"]
                x, y = int(width * spec["x"]), int(height * spec["y"])
                filters.append(
                    f"[{final_video_label}][{sprite_label}]overlay=x={x}:y={y}:"
                    f"eof_action=pass:enable='between(t\\,{start:.3f}\\,{end:.3f})'[{output_label}]"
                )
                final_video_label = output_label

            audio_labels = []
            voiceover = next((item for item, _path, _duration in audio_rows
                              if item.get("kind") == "voiceover"), None)
            if voiceover:
                idx = audio_input_indices[voiceover.get("asset_id")]
                filters.append(f"[{idx}:a:0]aresample=48000,atrim=duration={total_video:.3f},"
                               f"asetpts=PTS-STARTPTS[voice]")
                audio_labels.append("[voice]")

            for position, (item, offset) in enumerate(dialogue_offsets):
                pair = audio_lookup.get(item.get("asset_id"))
                if not pair:
                    continue
                idx = audio_input_indices[item.get("asset_id")]
                delay = max(0, int(offset * 1000))
                label = f"dlg{position}"
                filters.append(f"[{idx}:a:0]aresample=48000,adelay={delay}|{delay},"
                               f"atrim=duration={total_video:.3f}[{label}]")
                audio_labels.append(f"[{label}]")

            music = next((item for item, _path, _duration in audio_rows
                          if item.get("kind") in {"background_music", "music"}), None)
            if music:
                idx = audio_input_indices[music.get("asset_id")]
                filters.append(f"[{idx}:a:0]aresample=48000,volume=0.16,"
                               f"atrim=duration={total_video:.3f}[music]")
                audio_labels.append("[music]")

            if audio_labels:
                filters.append("".join(audio_labels) +
                    f"amix=inputs={len(audio_labels)}:duration=longest:dropout_transition=2,"
                    "alimiter=limit=0.95,atrim=duration=" + f"{total_video:.3f}[aout]")
                audio_map = "[aout]"
            else:
                filters.append(f"anullsrc=r=48000:cl=stereo,atrim=duration={total_video:.3f}[aout]")
                audio_map = "[aout]"

            command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", *inputs,
                "-filter_complex", ";".join(filters), "-map", f"[{final_video_label}]", "-map", audio_map]
            if subtitle_input_index is not None:
                command += ["-map", f"{subtitle_input_index}:s:0", "-c:s", "mov_text"]
            command += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
                "-t", f"{total_video:.3f}", str(output)]
            job.stage, job.progress = "mixing_audio_and_encoding", 90
            db.commit()
            result = subprocess.run(command, capture_output=True, text=True,
                                    timeout=1800, check=False)
            if result.returncode != 0 or not output.is_file() or output.stat().st_size < 1024:
                log.error("ffmpeg_render_failed job_id=%s stderr=%s", job.id,
                          (result.stderr or "")[-3000:])
                raise RenderError("FFmpeg could not assemble the final MP4. Check worker FFmpeg codecs and source assets.")
            raw_size = output.stat().st_size
            storage_key = uuid4().hex + ".mp4"
            final_path = root / storage_key
            shutil.copyfile(output, final_path)

        final_asset = MediaAsset(owner_id=job.owner_id, project_id=job.project_id,
            filename=f"{job.id[:8]}-final.mp4", mime_type="video/mp4",
            storage_key=storage_key, size_bytes=raw_size)
        db.add(final_asset)
        db.flush()
        entry = {"asset_id": final_asset.id, "url": f"/api/files/{final_asset.id}/video",
                 "filename": final_asset.filename, "mime_type": "video/mp4",
                 "size_bytes": raw_size, "kind": "final_video", "duration_seconds": round(total_video, 3)}
        subtitle_entries = []
        if srt_text:
            for suffix, mime_type, content in (
                ("srt", "application/x-subrip", srt_text),
                ("vtt", "text/vtt", vtt_text),
            ):
                subtitle_key = uuid4().hex + "." + suffix
                (root / subtitle_key).write_text(content, encoding="utf-8")
                subtitle_asset = MediaAsset(owner_id=job.owner_id, project_id=job.project_id,
                    filename=f"{job.id[:8]}-subtitles.{suffix}", mime_type=mime_type,
                    storage_key=subtitle_key, size_bytes=len(content.encode("utf-8")))
                db.add(subtitle_asset)
                db.flush()
                subtitle_entries.append({"asset_id": subtitle_asset.id,
                    "url": f"/api/files/{subtitle_asset.id}", "filename": subtitle_asset.filename,
                    "mime_type": mime_type, "size_bytes": subtitle_asset.size_bytes,
                    "kind": "subtitle_" + suffix, "timing_type": "estimated_duration_weighted",
                    "cue_count": len(subtitle_cues)})
        plan["generated_assets"] = assets + [entry] + subtitle_entries
        plan["subtitle_track"] = {"status": "embedded" if srt_text else "no_speech_timing",
            "timing_type": "estimated_duration_weighted" if srt_text else None,
            "cue_count": len(subtitle_cues), "embedded_in_mp4": bool(srt_text),
            "sidecar_formats": ["srt", "vtt"] if srt_text else []}
        plan["render_timeline"] = {"status": "rendered", "video_duration_seconds": round(total_video, 3),
            "scene_count": len(video_rows), "dialogue_tracks": len(dialogue_offsets),
            "voiceover_mixed": bool(voiceover), "background_music_mixed": bool(music),
            "audio_mix": "voiceover + delayed scene dialogue + optional background music"}
        job.plan_json = plan
        job.status, job.stage, job.progress = "rendered", "final_mp4_ready", 100
        job.output_url = entry["url"]
        job.error_message = None
        job.finished_at = now_utc()
        db.add(AuditLog(actor_user_id=None, action="video_job.rendered",
            target_type="video_job", target_id=job.id,
            details_json={"asset_id": final_asset.id, "scene_count": len(video_rows),
                          "size_bytes": raw_size}))
        db.commit()
        return {"id": job.id, "status": job.status, "stage": job.stage,
                "progress": job.progress, "output_url": job.output_url}
    except Exception as exc:
        log.exception("video_render_failed job_id=%s", job.id)
        job.status, job.stage, job.progress = "failed", "render_failed", 100
        job.error_message = (str(exc)[:480] if isinstance(exc, RenderError)
                             else "Final video rendering failed. Check FFmpeg and private media storage.")
        job.finished_at = now_utc()
        db.add(AuditLog(actor_user_id=None, action="video_job.render_failed",
            target_type="video_job", target_id=job.id, details_json={"reason": type(exc).__name__}))
        db.commit()
        return {"id": job.id, "status": job.status, "stage": job.stage, "progress": job.progress}
