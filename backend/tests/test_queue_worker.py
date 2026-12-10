from app.sandbox import queue_worker


def test_worker_stops_after_current_job_finishes(monkeypatch):
    calls = []
    heartbeats = []

    class FakeDB:
        closed = False
        def close(self):
            self.closed = True

    db = FakeDB()
    monkeypatch.setattr(queue_worker, "SessionLocal", lambda: db)
    monkeypatch.setattr(queue_worker, "write_heartbeat",
                        lambda session, worker_id, state: heartbeats.append(state))
    monkeypatch.setattr(queue_worker.settings, "worker_poll_seconds", 0.5)
    monkeypatch.setattr(queue_worker.signal, "signal", lambda *args: None)

    def run_one_tool_job(session):
        calls.append(session)
        queue_worker._stop(None, None)
        return {"id": "job-1", "status": "succeeded", "stage": "completed"}

    monkeypatch.setattr(queue_worker, "run_one_tool_job", run_one_tool_job)
    queue_worker._running = True
    queue_worker.main()

    assert calls == [db]
    assert db.closed is True
    assert queue_worker._running is False
    assert heartbeats == ["starting", "working", "stopped"]
