import base64
import pytest

from app.video.audio_generation import AudioProviderError, _extract_wav


def test_extract_wav_accepts_valid_inline_audio():
    raw = b"RIFF" + (40).to_bytes(4, "little") + b"WAVE" + b"fmt " + b"\x00" * 32
    encoded = base64.b64encode(raw).decode("ascii")
    result = _extract_wav({"candidates": [{"content": {"parts": [
        {"inlineData": {"mimeType": "audio/wav", "data": encoded}}
    ]}}]})
    assert result == raw


def test_extract_wav_rejects_non_wav_data():
    encoded = base64.b64encode(b"not an audio file").decode("ascii")
    with pytest.raises(AudioProviderError):
        _extract_wav({"candidates": [{"content": {"parts": [
            {"inlineData": {"mimeType": "audio/wav", "data": encoded}}
        ]}}]})


def test_extract_wav_rejects_missing_audio():
    with pytest.raises(AudioProviderError):
        _extract_wav({"candidates": [{"content": {"parts": [{"text": "No audio"}]}}]})
