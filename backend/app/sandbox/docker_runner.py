"""Docker-only execution for already-approved Python tools; never use in the API process."""
from __future__ import annotations
import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass

MAX_SOURCE_BYTES = 256 * 1024
MAX_INPUT_BYTES = 64 * 1024
MAX_OUTPUT_BYTES = 64 * 1024
MAX_WALL_SECONDS = 15

class SandboxError(RuntimeError):
    pass

@dataclass(frozen=True)
class SandboxResult:
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool = False

_WRAPPER = r"""
import json, os, subprocess, sys
source = "/work/tool.py"
input_path = "/work/input.json"
out_path, err_path = "/tmp/tool.stdout", "/tmp/tool.stderr"
try:
    with open(out_path, "wb") as out, open(err_path, "wb") as err:
        proc = subprocess.run([sys.executable, "-I", "-B", source, input_path],
                              stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                              cwd="/tmp", env={"PATH":"/usr/local/bin:/usr/bin:/bin",
                              "PYTHONDONTWRITEBYTECODE":"1"}, timeout=10, check=False)
        code = proc.returncode
except subprocess.TimeoutExpired:
    code = 124
except Exception:
    code = 125
def read_limited(path):
    try:
        with open(path, "rb") as stream:
            return stream.read(65537)[:65536].decode("utf-8", "replace")
    except Exception:
        return ""
print(json.dumps({"exit_code": code, "stdout": read_limited(out_path),
                  "stderr": read_limited(err_path)}, separators=(",", ":")))
"""

def run_python_tool(source: bytes, input_data: dict, *, image: str = "python:3.12-alpine",
                    docker_binary: str = "docker") -> SandboxResult:
    if not isinstance(source, bytes) or not source or len(source) > MAX_SOURCE_BYTES:
        raise SandboxError("Tool source is empty or exceeds the 256 KiB limit")
    if not isinstance(input_data, dict):
        raise SandboxError("Tool input must be a JSON object")
    try:
        encoded_input = json.dumps(input_data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise SandboxError("Tool input must contain JSON-compatible values") from exc
    if len(encoded_input) > MAX_INPUT_BYTES:
        raise SandboxError("Tool input exceeds the 64 KiB limit")
    if not image or "@" not in image:
        raise SandboxError("Sandbox image must be pinned by immutable digest")
    binary = shutil.which(docker_binary)
    if not binary:
        raise SandboxError("Docker is unavailable; sandbox execution is disabled")
    with tempfile.TemporaryDirectory(prefix="ai-video-tool-") as directory:
        source_path = os.path.join(directory, "tool.py")
        input_path = os.path.join(directory, "input.json")
        for path, content in ((source_path, source), (input_path, encoded_input)):
            with open(path, "wb") as stream:
                stream.write(content)
            os.chmod(path, 0o444)
        os.chmod(directory, 0o555)
        command = [
            binary, "run", "--rm", "--pull=never",
            "--network=none", "--read-only",
            "--memory=128m", "--memory-swap=128m", "--cpus=0.50",
            "--pids-limit=32", "--ulimit=nofile=64:64",
            "--cap-drop=ALL", "--security-opt=no-new-privileges",
            "--user=65534:65534", "--ipc=none",
            "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=8m",
            "--mount", f"type=bind,src={directory},dst=/work,readonly",
            "--workdir=/tmp", "--entrypoint=python",
            image, "-I", "-B", "-c", _WRAPPER,
        ]
        try:
            completed = subprocess.run(command, capture_output=True, text=True,
                                       timeout=MAX_WALL_SECONDS, check=False)
        except subprocess.TimeoutExpired as exc:
            raise SandboxError("Sandbox exceeded the 15-second wall-clock limit") from exc
        except OSError as exc:
            raise SandboxError("Docker sandbox could not be started") from exc
        if completed.returncode != 0:
            raise SandboxError("Sandbox container failed to start or was terminated")
        if len(completed.stdout.encode("utf-8", "replace")) > MAX_OUTPUT_BYTES + 1024:
            raise SandboxError("Sandbox returned oversized output")
        try:
            payload = json.loads(completed.stdout.strip().splitlines()[-1])
            result = SandboxResult(int(payload["exit_code"]), str(payload["stdout"])[:MAX_OUTPUT_BYTES],
                                   str(payload["stderr"])[:MAX_OUTPUT_BYTES], False)
        except (ValueError, KeyError, TypeError, IndexError) as exc:
            raise SandboxError("Sandbox returned an invalid result") from exc
        if result.exit_code == 124:
            return SandboxResult(124, result.stdout, "Tool timed out", True)
        if result.exit_code == 125:
            raise SandboxError("Sandbox wrapper could not run the tool")
        return result
