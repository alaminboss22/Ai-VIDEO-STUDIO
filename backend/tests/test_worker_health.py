from datetime import datetime, timezone
from app.database import Base, engine, SessionLocal
from app.models import SystemSetting
from app.sandbox.worker_health import resource_snapshot, write_heartbeat

Base.metadata.create_all(bind=engine)

def test_worker_heartbeat_persists_resource_snapshot():
    worker_id = "test-worker-health"
    with SessionLocal() as db:
        value = write_heartbeat(db, worker_id, "idle")
        row = db.get(SystemSetting, "worker_health:" + worker_id)
        assert row is not None
        assert row.value_json["worker_id"] == worker_id
        assert row.value_json["state"] == "idle"
        assert row.value_json["heartbeat_at"]
        assert "process_rss_mb" in row.value_json
        assert "load_1m" in row.value_json
        value2 = write_heartbeat(db, worker_id, "stopped")
        assert value2["state"] == "stopped"
        assert db.get(SystemSetting, "worker_health:" + worker_id).value_json["state"] == "stopped"

def test_resource_snapshot_is_json_friendly():
    snapshot = resource_snapshot()
    assert isinstance(snapshot["pid"], int)
    assert isinstance(snapshot["platform"], str)
    assert snapshot["process_rss_mb"] is None or isinstance(snapshot["process_rss_mb"], float)
