"""Worker heartbeat and lightweight host resource snapshot."""
from datetime import datetime, timezone
import os
import platform
import re

def resource_snapshot():
    rss_kb = None
    try:
        with open("/proc/self/status", "r", encoding="ascii") as stream:
            for line in stream:
                if line.startswith("VmRSS:"):
                    rss_kb = int(line.split()[1])
                    break
    except (OSError, ValueError, IndexError):
        pass
    try:
        load_1m = round(os.getloadavg()[0], 2)
    except (AttributeError, OSError):
        load_1m = None
    return {
        "pid": os.getpid(),
        "platform": platform.system().lower(),
        "python": platform.python_version(),
        "process_rss_mb": round(rss_kb / 1024, 1) if rss_kb is not None else None,
        "load_1m": load_1m,
    }

def write_heartbeat(db, worker_id: str, state: str, *, active_job_id=None):
    from app.models import SystemSetting
    key = "worker_health:" + re.sub(r"[^A-Za-z0-9_.-]", "_", worker_id)[:100]
    item = db.get(SystemSetting, key)
    value = {
        "worker_id": worker_id,
        "state": state,
        "active_job_id": active_job_id,
        "heartbeat_at": datetime.now(timezone.utc).isoformat(),
        **resource_snapshot(),
    }
    if item is None:
        item = SystemSetting(key=key, value_json=value)
        db.add(item)
    else:
        item.value_json = value
        item.updated_at = datetime.now(timezone.utc)
    db.commit()
    return value
