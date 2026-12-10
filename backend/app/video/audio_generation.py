"""Google Cloud Gemini 3.8 Flash TTS adapter via Vertex AI (ADC only)."""
import base64
import binascii
import re

import google.auth
from google.auth.transport.requests import Request
import httpx

MAX_AUDIO_BYTES = 30 * 1024 * 1024
MAX_RESPONSE_BYTES = 42 * 1024 * 1024
TIMEOUT = httpx.Timeout(180.0, connect=15.0)
VOICE_NAMES = {
    "Zephyr", "Puck", "Charon", "Kore", "Fenrir", "Leda", "Orus",
    "Aoede", "Callirrhoe", "Autonoe", "Enceladus", "Iapetus",
    "Umbriel", "Algieba", "Despina", "Erinome", "Algenib",
    "Rasalgethi", "Laomedeia", "Achernar", "Alnilam", "Schedar",
    "Gacrux", "Pulcherrima", "Achird", "Zubenelgenubi", "Vindemiatrix",
    "Sadachbia", "Sadaltager", "Sulafat",
}


class AudioProviderError(Exception):
    pass


def _extract_wav(data):
    candidates = data.get("candidates") or []
    for candidate in candidates:
        content = candidate.get("content") or {}
        for part in content.get("parts") or []:
            inline = part.get("inlineData") or part.get("inline_data") or {}
            encoded = inline.get("data")
            mime = inline.get("mimeType") or inline.get("mime_type") or ""
            if not encoded:
                continue
            if mime and mime.lower() not in {"audio/wav", "audio/x-wav"}:
                continue
            try:
                raw = base64.b64decode(encoded, validate=True)
            except (ValueError, binascii.Error) as exc:
                raise AudioProviderError("Google returned invalid encoded audio.") from exc
            if not raw or len(raw) > MAX_AUDIO_BYTES:
                raise AudioProviderError("Generated audio is empty or exceeds the 30 MB limit.")
            if len(raw) < 44 or raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
                raise AudioProviderError("Google returned data that is not a WAV audio file.")
            return raw
    raise AudioProviderError("Gemini TTS returned no WAV audio output.")


def generate_speech(project: str, location: str, model: str, text: str,
                    voice: str = "Kore", style: str = "Natural, clear narration"):
    if model != "gemini-3.8-flash-tts":
        raise AudioProviderError("Use the supported gemini-3.8-flash-tts model.")
    if not re.fullmatch(r"[a-z][a-z0-9-]{4,62}", project or ""):
        raise AudioProviderError("Set a valid GOOGLE_CLOUD_PROJECT for the audio worker.")
    if location not in {"global", "us", "eu"}:
        raise AudioProviderError("Set GOOGLE_CLOUD_LOCATION to global, us, or eu.")
    if not text or len(text) > 12000:
        raise AudioProviderError("Speech text must contain 1 to 12000 characters.")
    if voice not in VOICE_NAMES:
        voice = "Kore"
    style = str(style or "Natural, clear narration")[:500]
    try:
        credentials, _ = google.auth.default(
            scopes=["https://www.googleapis.com/auth/cloud-platform"])
        if not credentials.valid:
            credentials.refresh(Request())
        token = credentials.token
        if not token:
            raise AudioProviderError("Google Cloud ADC did not provide an access token.")
        host = "https://aiplatform.googleapis.com" if location == "global" else f"https://aiplatform.{location}.rep.googleapis.com"
        url = (f"{host}/v1/projects/{project}/locations/{location}/publishers/google/"
               f"models/{model}:generateContent")
        body = {
            "contents": [{
                "role": "user",
                "parts": [{"text": text, "speechMetadata": {"style": style}}],
            }],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"voice": voice}},
            },
        }
        with httpx.Client(timeout=TIMEOUT, follow_redirects=False) as client:
            chunks = bytearray()
            with client.stream("POST", url, headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            }, json=body) as response:
                if response.status_code >= 400:
                    raise AudioProviderError("Google Vertex AI rejected the TTS request; check project, IAM and model access.")
                length = response.headers.get("content-length")
                if length and int(length) > MAX_RESPONSE_BYTES:
                    raise AudioProviderError("Google TTS response exceeds the configured size limit.")
                for chunk in response.iter_bytes(1024 * 1024):
                    chunks.extend(chunk)
                    if len(chunks) > MAX_RESPONSE_BYTES:
                        raise AudioProviderError("Google TTS response exceeds the configured size limit.")
        try:
            data = __import__("json").loads(chunks)
        except (ValueError, TypeError) as exc:
            raise AudioProviderError("Google Vertex AI returned an invalid TTS response.") from exc
        return _extract_wav(data)
    except AudioProviderError:
        raise
    except Exception as exc:
        # Do not expose credential paths, access tokens, or provider response bodies.
        raise AudioProviderError("Could not authenticate with Google Cloud or generate speech.") from exc
