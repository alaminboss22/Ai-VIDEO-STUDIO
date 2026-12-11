"""Optional CPU WhisperX forced alignment for known TTS transcripts.

The aligner is opt-in because its PyTorch/model footprint is substantial.
If unavailable or alignment fails, callers must retain explicitly estimated timings.
"""
from __future__ import annotations

import logging
import os
import tempfile
import threading
import wave
from pathlib import Path
from typing import Any

log = logging.getLogger("video-forced-alignment")
_MODEL_CACHE: dict[str, tuple[Any, Any]] = {}
_MODEL_LOCK = threading.Lock()


def _load_model(language: str, device: str = "cpu"):
    key = f"{language}:{device}"
    with _MODEL_LOCK:
        if key not in _MODEL_CACHE:
            try:
                import whisperx
            except ImportError as exc:
                raise RuntimeError("WhisperX is not installed; install requirements-alignment.txt.") from exc
            model, metadata = whisperx.load_align_model(
                language_code=language, device=device)
            _MODEL_CACHE[key] = (model, metadata)
    return _MODEL_CACHE[key]


def align_wav_transcript(raw_wav: bytes, transcript: str, language: str = "en"):
    """Return acoustic word timings or None; never silently label estimates as aligned."""
    if os.getenv("ENABLE_FORCED_ALIGNMENT", "false").lower() not in {"1", "true", "yes"}:
        return None
    language = (language or "en").strip().lower()
    if not language.isalpha() or len(language) not in {2, 3}:
        log.warning("forced_alignment_skipped_invalid_language")
        return None
    if not transcript or len(transcript) > 12000 or len(raw_wav) > 30 * 1024 * 1024:
        return None
    try:
        import whisperx
        with tempfile.TemporaryDirectory(prefix="vax-align-") as temp_dir:
            path = Path(temp_dir) / "speech.wav"
            path.write_bytes(raw_wav)
            with wave.open(str(path), "rb") as wav:
                duration = wav.getnframes() / wav.getframerate()
            if duration <= 0:
                return None
            audio = whisperx.load_audio(str(path))
            model, metadata = _load_model(language, "cpu")
            aligned = whisperx.align(
                [{"start": 0.0, "end": duration, "text": transcript}],
                model, metadata, audio, "cpu", return_char_alignments=False)
        words = []
        for segment in aligned.get("segments", []):
            for item in segment.get("words", []):
                token = str(item.get("word") or "").strip()
                start, end = item.get("start"), item.get("end")
                if not token or start is None or end is None:
                    continue
                start, end = max(0.0, float(start)), min(duration, float(end))
                if end <= start:
                    continue
                words.append({"word": token, "start_seconds": round(start, 3),
                              "end_seconds": round(end, 3), "timing_type": "forced_alignment"})
        return words or None
    except Exception:
        # Model downloads, unsupported languages, audio issues and OOM must not
        # fail an otherwise valid TTS job. The caller keeps labelled estimates.
        log.exception("forced_alignment_failed_falling_back_to_estimates")
        return None
