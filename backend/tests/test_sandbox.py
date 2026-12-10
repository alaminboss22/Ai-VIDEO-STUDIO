from app.sandbox import docker_runner, github_source
import base64

def test_docker_runner_rejects_mutable_image_before_start(monkeypatch):
    monkeypatch.setattr(docker_runner.shutil, "which", lambda name: "/usr/bin/docker")
    monkeypatch.setattr(docker_runner.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not start")))
    try:
        docker_runner.run_python_tool(b"print('hi')", {}, image="python:3.12-alpine")
        assert False, "expected pinned image error"
    except docker_runner.SandboxError as exc:
        assert "pinned by immutable digest" in str(exc)

def test_docker_runner_sets_isolation_flags(monkeypatch):
    monkeypatch.setattr(docker_runner.shutil, "which", lambda name: "/usr/bin/docker")
    captured = {}
    class Result:
        returncode = 0
        stdout = '{"exit_code":0,"stdout":"ok","stderr":""}'
        stderr = ""
    def fake_run(command, **kwargs):
        captured["command"] = command
        captured["kwargs"] = kwargs
        return Result()
    monkeypatch.setattr(docker_runner.subprocess, "run", fake_run)
    result = docker_runner.run_python_tool(b"print('ok')", {"x":1}, image="registry.example/sandbox@sha256:" + "a"*64)
    command = captured["command"]
    assert "--network=none" in command
    assert "--read-only" in command
    assert "--cap-drop=ALL" in command
    assert "--pids-limit=32" in command
    assert "--memory=128m" in command
    assert "--pull=never" in command
    assert result.stdout == "ok"
    assert captured["kwargs"]["timeout"] == 15

def test_github_source_validates_blob_sha_and_size(monkeypatch):
    content = b"print('safe')"
    encoded = base64.b64encode(content).decode()
    class Response:
        status_code = 200
        def json(self):
            return {"sha":"a"*40,"encoding":"base64","size":len(content),"content":encoded}
    monkeypatch.setattr(github_source.httpx,"get",lambda *a,**k:Response())
    assert github_source.fetch_approved_python_source("owner/repo","a"*40) == content
    try:
        github_source.fetch_approved_python_source("owner/repo","b"*40)
        assert False, "expected SHA mismatch"
    except github_source.GithubSourceError:
        pass
