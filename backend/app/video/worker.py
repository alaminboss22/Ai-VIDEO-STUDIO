"""Dedicated polling process for AI video pre-production jobs."""
import logging
import os
import signal
import time
from app.database import SessionLocal
from app.sandbox.worker_health import write_heartbeat
from app.settings import settings
from app.video.pipeline import run_one_video_job
from app.video.images import run_one_image_job
from app.video.videos import run_one_video_clip_job
from app.video.audio import run_one_audio_job
from app.video.render import render_video_job

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("video-worker")
_running = True
_worker_id = os.getenv("VIDEO_WORKER_ID", f"video-worker-{os.getpid()}")


def _stop(signum, frame):
    global _running
    _running = False


def _heartbeat(state):
    db = SessionLocal()
    try:
        write_heartbeat(db, _worker_id, state)
    finally:
        db.close()


def main():
    global _running
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    poll = max(1.0, min(settings.worker_poll_seconds, 60.0))
    log.info("Video worker started id=%s poll=%.1f", _worker_id, poll)
    try:
        _heartbeat("starting")
        while _running:
            try:
                _heartbeat("working")
                db = SessionLocal()
                try:
                    result = render_video_job(db) or run_one_audio_job(db) or run_one_video_clip_job(db) or run_one_image_job(db) or run_one_video_job(db)
                    if result:
                        log.info("video_job_finished id=%s status=%s stage=%s",
                                 result["id"], result["status"], result["stage"])
                    else:
                        _heartbeat("idle")
                        deadline = time.monotonic() + poll
                        while _running and time.monotonic() < deadline:
                            time.sleep(min(1.0, max(0.05, deadline - time.monotonic())))
                finally:
                    db.close()
            except Exception:
                log.exception("video_worker_iteration_failed")
                if _running:
                    time.sleep(min(1.0, poll))
    finally:
        try:
            _heartbeat("stopped")
        except Exception:
            log.exception("Could not persist final video worker heartbeat")
        log.info("Video worker stopped id=%s", _worker_id)


if __name__ == "__main__":
    main()
