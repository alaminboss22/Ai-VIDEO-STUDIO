"""Dedicated polling worker with heartbeat and graceful shutdown."""
import logging
import os
import signal
import time
from app.database import SessionLocal
from app.sandbox.queue import run_one_tool_job
from app.sandbox.worker_health import write_heartbeat
from app.settings import settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("tool-worker")
_running = True
_worker_id = os.getenv("WORKER_ID", f"worker-{os.getpid()}")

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
    poll = max(0.5, min(settings.worker_poll_seconds, 60.0))
    log.info("Tool queue worker started worker_id=%s poll_seconds=%.1f", _worker_id, poll)
    try:
        _heartbeat("starting")
        while _running:
            try:
                _heartbeat("working")
                db = SessionLocal()
                try:
                    result = run_one_tool_job(db)
                    if result:
                        log.info("tool_job_finished job_id=%s status=%s stage=%s",
                                 result["id"], result["status"], result["stage"])
                    else:
                        _heartbeat("idle")
                        # Short sleeps allow prompt signal handling and regular heartbeats.
                        deadline = time.monotonic() + poll
                        while _running and time.monotonic() < deadline:
                            time.sleep(min(1.0, max(0.05, deadline - time.monotonic())))
                finally:
                    db.close()
            except Exception:
                log.exception("worker_iteration_failed worker_id=%s", _worker_id)
                if _running:
                    time.sleep(min(1.0, poll))
        log.info("Tool worker received shutdown; no further jobs will be claimed")
    finally:
        try:
            _heartbeat("stopped")
        except Exception:
            log.exception("Could not persist final worker heartbeat")
        log.info("Tool queue worker stopped worker_id=%s", _worker_id)

if __name__ == "__main__":
    main()
