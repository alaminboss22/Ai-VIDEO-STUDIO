"""Google Gemini Interactions API image-to-video adapter (fixed host, async polling)."""
import base64
import binascii
import json
import re
import time
from urllib.parse import quote

import httpx

API_ROOT = "https://generativelanguage.googleapis.com/v1beta"
MAX_VIDEO_BYTES = 100 * 1024 * 1024
MAX_INTERACTION_BYTES = 140 * 1024 * 1024
TIMEOUT = httpx.Timeout(180.0, connect=10.0)


class VideoProviderError(Exception):
    pass


def _interaction_id(data):
    value = data.get("id")
    if not isinstance(value, str) or not re.fullmatch(r"v1_[A-Za-z0-9_-]{8,300}", value):
        raise VideoProviderError("Google returned an invalid video interaction identifier.")
    return value


def _decode_video(interaction):
    for step in interaction.get("steps") or []:
        if step.get("type") != "model_output":
            continue
        for item in step.get("content") or []:
            if item.get("type") != "video":
                continue
            encoded = item.get("data")
            if not isinstance(encoded, str) or not encoded:
                continue
            try:
                raw = base64.b64decode(encoded, validate=True)
            except (ValueError, binascii.Error) as exc:
                raise VideoProviderError("Google returned invalid encoded video data.") from exc
            if not raw or len(raw) > MAX_VIDEO_BYTES:
                raise VideoProviderError("Generated video is empty or exceeds the 100 MB limit.")
            if len(raw) < 12 or raw[4:8] != b"ftyp":
                raise VideoProviderError("Google returned data that is not an MP4 video.")
            return raw
    raise VideoProviderError("Google completed the interaction without an inline video output.")


def _bounded_json(response, label):
    if response.status_code >= 400:
        raise VideoProviderError(f"{label} rejected the configured model or request.")
    length = response.headers.get("content-length")
    if length and int(length) > MAX_INTERACTION_BYTES:
        raise VideoProviderError("Google video response exceeded the configured size limit.")
    chunks = bytearray()
    for chunk in response.iter_bytes(1024 * 1024):
        chunks.extend(chunk)
        if len(chunks) > MAX_INTERACTION_BYTES:
            raise VideoProviderError("Google video response exceeded the configured size limit.")
    try:
        return json.loads(chunks)
    except (ValueError, TypeError) as exc:
        raise VideoProviderError(f"{label} returned an invalid response.") from exc


def generate_video(api_key: str, model: str, prompt: str, image_bytes: bytes,
                   image_mime: str, aspect_ratio: str = "9:16", duration_seconds: int = 6):
    """Submit image-to-video to Gemini Omni and poll until an inline MP4 is ready."""
    if model != "gemini-omni-1.2-flash":
        raise VideoProviderError("Use the supported Gemini video model gemini-omni-1.2-flash.")
    if not prompt or len(prompt) > 6000:
        raise VideoProviderError("Video prompt must contain 1 to 6000 characters.")
    if image_mime not in {"image/png", "image/jpeg", "image/webp"}:
        raise VideoProviderError("Unsupported scene reference image type.")
    if not image_bytes or len(image_bytes) > 10 * 1024 * 1024:
        raise VideoProviderError("Scene reference image is empty or exceeds 10 MB.")
    if aspect_ratio not in {"9:16", "16:9"}:
        aspect_ratio = "9:16"
    duration_seconds = max(3, min(15, int(duration_seconds)))
    body = {
        "model": model,
        "input": [
            {"type": "image", "data": base64.b64encode(image_bytes).decode("ascii"),
             "mime_type": image_mime},
            {"type": "text", "text": prompt},
        ],
        "response_format": {
            "type": "video", "delivery": "inline",
            "duration": f"{duration_seconds}s", "resolution": "720p",
            "aspect_ratio": aspect_ratio,
        },
        "background": True,
        "store": True,
        "stream": False,
    }
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
    try:
        with httpx.Client(timeout=TIMEOUT, follow_redirects=False) as client:
            created = client.post(f"{API_ROOT}/interactions", headers=headers, json=body)
            if created.status_code >= 400:
                raise VideoProviderError("Google Gemini rejected the video generation request.")
            try:
                created_data = created.json()
            except ValueError as exc:
                raise VideoProviderError("Google returned an invalid video interaction response.") from exc
            interaction_id = _interaction_id(created_data)
            deadline = time.monotonic() + 20 * 60
            interaction = created_data
            while interaction.get("status") not in {"completed", "failed"}:
                if time.monotonic() >= deadline:
                    raise VideoProviderError("Google video generation timed out; retry the scene later.")
                time.sleep(10)
                url = f"{API_ROOT}/interactions/{quote(interaction_id, safe='')}"
                with client.stream("GET", url, headers=headers) as response:
                    interaction = _bounded_json(response, "Google video interaction")
            if interaction.get("status") != "completed":
                raise VideoProviderError("Google could not generate this scene.")
            return _decode_video(interaction)
    except VideoProviderError:
        raise
    except httpx.TimeoutException as exc:
        raise VideoProviderError("Google video generation timed out.") from exc
    except httpx.RequestError as exc:
        raise VideoProviderError("Could not reach Google video generation.") from exc
