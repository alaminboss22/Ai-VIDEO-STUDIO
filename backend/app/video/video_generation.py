"""Google Gemini API Veo video generation adapter (fixed host, async operation polling)."""
import base64
import re
import time
from urllib.parse import urlparse

import httpx

TIMEOUT = httpx.Timeout(90.0, connect=10.0)
MAX_VIDEO_BYTES = 100 * 1024 * 1024
API_ROOT = "https://generativelanguage.googleapis.com/v1beta"


class VideoProviderError(Exception):
    pass


def _json(response, label):
    if response.status_code >= 400:
        raise VideoProviderError(f"{label} rejected the configured video model or request.")
    try:
        return response.json()
    except ValueError as exc:
        raise VideoProviderError(f"{label} returned an invalid response.") from exc


def _operation_name(data):
    name = data.get("name")
    if not isinstance(name, str) or not re.fullmatch(r"operations/[A-Za-z0-9._-]+", name):
        raise VideoProviderError("Video provider returned an invalid operation identifier.")
    return name


def _video_uri(operation):
    response = operation.get("response") or {}
    samples = (response.get("generateVideoResponse") or {}).get("generatedSamples") or []
    if not samples:
        samples = response.get("generatedVideos") or []
    try:
        uri = samples[0]["video"]["uri"]
    except (KeyError, IndexError, TypeError) as exc:
        raise VideoProviderError("Video provider completed without a downloadable video.") from exc
    parsed = urlparse(uri)
    if (parsed.scheme != "https" or parsed.hostname != "generativelanguage.googleapis.com"
            or parsed.port not in (None, 443) or parsed.username or parsed.password):
        raise VideoProviderError("Video provider returned an unsupported video location.")
    return uri


def generate_video(api_key: str, model: str, prompt: str, image_bytes: bytes,
                   image_mime: str, aspect_ratio: str = "9:16", duration_seconds: int = 8):
    """Submit image-to-video, poll the provider operation, then download bounded MP4 bytes."""
    if not re.fullmatch(r"veo-[A-Za-z0-9._-]{1,100}", model):
        raise VideoProviderError("Use a supported Google Veo model identifier (veo-*).")
    if not prompt or len(prompt) > 6000:
        raise VideoProviderError("Video prompt must contain 1 to 6000 characters.")
    if image_mime not in {"image/png", "image/jpeg", "image/webp"}:
        raise VideoProviderError("Unsupported scene reference image type.")
    if not image_bytes or len(image_bytes) > 10 * 1024 * 1024:
        raise VideoProviderError("Scene reference image is empty or exceeds 10 MB.")
    if aspect_ratio not in {"9:16", "16:9"}:
        aspect_ratio = "9:16"
    duration_seconds = max(5, min(8, int(duration_seconds)))
    endpoint = f"{API_ROOT}/models/{model}:predictLongRunning"
    body = {
        "instances": [{
            "prompt": prompt,
            "image": {
                "bytesBase64Encoded": base64.b64encode(image_bytes).decode("ascii"),
                "mimeType": image_mime,
            },
        }],
        "parameters": {
            "aspectRatio": aspect_ratio,
            "durationSeconds": duration_seconds,
            "sampleCount": 1,
            "resolution": "720p",
        },
    }
    try:
        with httpx.Client(timeout=TIMEOUT, follow_redirects=False) as client:
            started = client.post(endpoint, params={"key": api_key}, json=body)
            operation_name = _operation_name(_json(started, "Google Veo"))
            deadline = time.monotonic() + 20 * 60
            operation = None
            while time.monotonic() < deadline:
                time.sleep(10)
                checked = client.get(f"{API_ROOT}/{operation_name}", params={"key": api_key})
                operation = _json(checked, "Google Veo operation")
                if operation.get("error"):
                    raise VideoProviderError("Google Veo could not generate this scene.")
                if operation.get("done") is True:
                    break
            else:
                raise VideoProviderError("Google Veo generation timed out; retry the scene later.")
            uri = _video_uri(operation)
            chunks = bytearray()
            with client.stream("GET", uri, params={"key": api_key}) as downloaded:
                if downloaded.status_code >= 400:
                    raise VideoProviderError("Google Veo video download failed.")
                length = downloaded.headers.get("content-length")
                if length and int(length) > MAX_VIDEO_BYTES:
                    raise VideoProviderError("Generated video exceeds the 100 MB limit.")
                for chunk in downloaded.iter_bytes(1024 * 1024):
                    chunks.extend(chunk)
                    if len(chunks) > MAX_VIDEO_BYTES:
                        raise VideoProviderError("Generated video exceeds the 100 MB limit.")
            raw = bytes(chunks)
    except VideoProviderError:
        raise
    except httpx.TimeoutException as exc:
        raise VideoProviderError("Google Veo request timed out.") from exc
    except httpx.RequestError as exc:
        raise VideoProviderError("Could not reach Google Veo video generation.") from exc

    if not raw or len(raw) > MAX_VIDEO_BYTES:
        raise VideoProviderError("Generated video is empty or exceeds the 100 MB limit.")
    if len(raw) < 12 or raw[4:8] != b"ftyp":
        raise VideoProviderError("Google Veo returned data that is not an MP4 video.")
    return raw
