"""Long-running queue worker entry point.

Start from the backend directory:
    python -m app.sandbox.queue_worker

Run this only on a dedicated worker host with Docker installed. The public API
must not share this process or Docker access.
"""
import logging
import signal
import time
from app.database import SessionLocal
from app.sandbox.queue import run_one_tool_job
from app.settings import settings

logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s")
log=logging.getLogger("tool-worker")
_running=True

def _stop(signum, frame):
    global _running
    _running=False

def main():
    global _running
    signal.signal(signal.SIGTERM,_stop)
    signal.signal(signal.SIGINT,_stop)
    log.info("Tool queue worker started; polling every %.1f seconds",settings.worker_poll_seconds)
    while _running:
        db=SessionLocal()
        try:
            result=run_one_tool_job(db)
            if result:
                log.info("Tool job %s finished with status=%s",result["id"],result["status"])
            else:
                time.sleep(max(0.5,min(settings.worker_poll_seconds,60.0)))
        except Exception:
            log.exception("Queue polling iteration failed")
            time.sleep(max(1.0,min(settings.worker_poll_seconds,60.0)))
        finally:
            db.close()
    log.info("Tool queue worker stopped")

if __name__=="__main__":
    main()
