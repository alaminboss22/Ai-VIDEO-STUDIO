"""Fixed-endpoint image generation adapters for OpenAI and Gemini."""
import base64
import binascii
import httpx

TIMEOUT = httpx.Timeout(90.0, connect=10.0)
MAX_IMAGE_BYTES = 10 * 1024 * 1024


class ImageProviderError(Exception):
    pass


def _decode_image(encoded: str, mime_type: str = "image/png"):
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ImageProviderError("Image provider returned invalid base64 data.") from exc
    if not raw or len(raw) > MAX_IMAGE_BYTES:
        raise ImageProviderError("Generated image is empty or exceeds the 10 MB limit.")
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return raw, "image/png", ".png"
    if raw.startswith(b"\xff\xd8\xff"):
        return raw, "image/jpeg", ".jpg"
    if raw.startswith(b"RIFF") and raw[8:12] == b"WEBP":
        return raw, "image/webp", ".webp"
    raise ImageProviderError("Provider output is not a supported PNG, JPEG, or WebP image.")


def generate_image(provider: str, api_key: str, model: str, prompt: str):
    prompt = prompt.strip()
    if not prompt or len(prompt) > 6000:
        raise ImageProviderError("Image prompt must contain 1 to 6000 characters.")
    if provider == "openai":
        try:
            response = httpx.post(
                "https://api.openai.com/v1/images/generations",
                headers={"Authorization": f"Bearer {api_key}"},
                json={"model": model, "prompt": prompt, "size": "1024x1024",
                      "n": 1, **({} if model.lower().startswith("gpt-image") else {"response_format": "b64_json"})},
                timeout=TIMEOUT, follow_redirects=False,
            )
        except httpx.TimeoutException as exc:
            raise ImageProviderError("OpenAI image generation timed out.") from exc
        except httpx.RequestError as exc:
            raise ImageProviderError("Could not reach OpenAI image generation.") from exc
        if response.status_code >= 400:
            raise ImageProviderError("OpenAI image generation rejected the configured model or request.")
        try:
            data = response.json()
            encoded = data["data"][0]["b64_json"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ImageProviderError("OpenAI returned an unexpected image response.") from exc
        return _decode_image(encoded)

    if provider == "google_gemini":
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        body = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]},
        }
        try:
            response = httpx.post(url, headers={"x-goog-api-key": api_key},
                json=body, timeout=TIMEOUT, follow_redirects=False)
        except httpx.TimeoutException as exc:
            raise ImageProviderError("Google Gemini image generation timed out.") from exc
        except httpx.RequestError as exc:
            raise ImageProviderError("Could not reach Google Gemini image generation.") from exc
        if response.status_code >= 400:
            raise ImageProviderError("Google Gemini rejected the configured image model or request.")
        try:
            parts = response.json()["candidates"][0]["content"]["parts"]
            image_part = next(part["inlineData"] for part in parts if "inlineData" in part)
            encoded = image_part["data"]
            mime = image_part.get("mimeType", "image/png")
        except (ValueError, KeyError, IndexError, TypeError, StopIteration) as exc:
            raise ImageProviderError("Google Gemini returned no image data.") from exc
        return _decode_image(encoded, mime)

    raise ImageProviderError("This provider does not have an image-generation adapter.")
