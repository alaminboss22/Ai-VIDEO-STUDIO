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
    def fake_popen(command, **kwargs):
        captured["command"] = command
        captured["kwargs"] = kwargs
        class Process:
            returncode = 0
            def communicate(self, timeout=None):
                return ('{"exit_code":0,"stdout":"ok","stderr":""}', "")
        return Process()
    monkeypatch.setattr(docker_runner.subprocess, "Popen", fake_popen)
    result = docker_runner.run_python_tool(b"print('ok')", {"x":1}, image="registry.example/sandbox@sha256:" + "a"*64)
    command = captured["command"]
    assert "--network=none" in command
    assert "--read-only" in command
    assert "--cap-drop=ALL" in command
    assert "--pids-limit=32" in command
    assert "--memory=128m" in command
    assert "--pull=never" in command
    assert result.stdout == "ok"
    assert captured["kwargs"]["stdout"] == docker_runner.subprocess.PIPE
    assert captured["kwargs"]["stderr"] == docker_runner.subprocess.PIPE
    assert captured["kwargs"]["text"] is True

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


def test_cancellation_kills_only_validated_cidfile_container(tmp_path, monkeypatch):
    cid = tmp_path / "container.cid"
    cid.write_text("abcdef0123456789abcdef0123456789")
    calls = []
    class Result:
        returncode = 0
    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return Result()
    monkeypatch.setattr(docker_runner.subprocess, "run", fake_run)
    assert docker_runner._kill_cidfile_container("/usr/bin/docker", str(cid)) is True
    assert calls[0][0] == ["/usr/bin/docker", "kill", "abcdef0123456789abcdef0123456789"]

def test_cancellation_rejects_untrusted_container_id(tmp_path, monkeypatch):
    cid = tmp_path / "container.cid"
    cid.write_text("--all")
    monkeypatch.setattr(docker_runner.subprocess, "run",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not kill arbitrary target")))
    assert docker_runner._kill_cidfile_container("/usr/bin/docker", str(cid)) is False


def test_runner_cancels_its_container_when_callback_requests_stop(tmp_path, monkeypatch):
    monkeypatch.setattr(docker_runner.shutil, "which", lambda name: "/usr/bin/docker")
    killed = []
    class KillResult:
        returncode = 0
    monkeypatch.setattr(docker_runner.subprocess, "run",
        lambda command, **kwargs: (killed.append(command), KillResult())[1])
    class Process:
        returncode = 0
        calls = 0
        def communicate(self, timeout=None):
            self.calls += 1
            if self.calls == 1:
                raise docker_runner.subprocess.TimeoutExpired("docker run", timeout)
            return ("", "")
    def fake_popen(command, **kwargs):
        cid_path = command[command.index("--cidfile") + 1]
        with open(cid_path, "w", encoding="ascii") as stream:
            stream.write("abcdef0123456789abcdef0123456789")
        return Process()
    monkeypatch.setattr(docker_runner.subprocess, "Popen", fake_popen)
    try:
        docker_runner.run_python_tool(
            b"print('never')", {},
            image="registry.example/sandbox@sha256:" + "a"*64,
            cancel_check=lambda: True,
        )
        assert False, "expected cancellation"
    except docker_runner.SandboxCancelled:
        pass
    assert killed == [["/usr/bin/docker", "kill", "abcdef0123456789abcdef0123456789"]]


# Opt-in only: requires a dedicated Docker-enabled CI/worker host and a preloaded
# trusted image pinned by digest. Normal GitHub CI never starts Docker.
def test_live_docker_sandbox_smoke():
    import os
    import pytest
    image = os.getenv("SANDBOX_LIVE_IMAGE", "")
    if os.getenv("SANDBOX_LIVE_TEST") != "1":
        pytest.skip("set SANDBOX_LIVE_TEST=1 on an isolated Docker host")
    if not image or "@sha256:" not in image:
        pytest.fail("SANDBOX_LIVE_IMAGE must be pinned to an immutable sha256 digest")
    if not docker_runner.shutil.which("docker"):
        pytest.fail("Docker CLI is required for the opt-in live sandbox test")
    result = docker_runner.run_python_tool(
        b"print('live-sandbox-ok')", {}, image=image
    )
    assert result.exit_code == 0
    assert result.stdout.strip() == "live-sandbox-ok"
    assert not result.timed_out


def test_live_docker_sandbox_cancellation():
    import os
    import time
    import pytest
    image = os.getenv("SANDBOX_LIVE_IMAGE", "")
    if os.getenv("SANDBOX_LIVE_TEST") != "1":
        pytest.skip("set SANDBOX_LIVE_TEST=1 on an isolated Docker host")
    if not image or "@sha256:" not in image:
        pytest.fail("SANDBOX_LIVE_IMAGE must be pinned to an immutable sha256 digest")
    if not docker_runner.shutil.which("docker"):
        pytest.fail("Docker CLI is required for the opt-in live sandbox test")
    started = time.monotonic()
    with pytest.raises(docker_runner.SandboxCancelled):
        docker_runner.run_python_tool(
            b"import time; time.sleep(30)", {}, image=image,
            cancel_check=lambda: time.monotonic() - started > 1.0,
        )
