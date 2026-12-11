"""Estimated grapheme-to-viseme event planning for character dialogue.

These are visual animation cues, not acoustic phoneme alignment. Word boundaries
come from WhisperX when enabled or explicitly estimated TTS duration timings.
A renderer still needs a character mouth rig or sprite atlas to display them.
"""
from __future__ import annotations

_DIGRAPHS = {
    "sh": "sh_ch_j", "ch": "sh_ch_j", "j": "sh_ch_j", "zh": "sh_ch_j",
    "th": "th", "dh": "th", "ph": "fv", "wh": "wide",
    "oo": "round", "ou": "round", "ow": "round", "oh": "round",
    "ee": "wide", "ea": "wide", "ay": "wide", "ai": "wide",
    "qu": "round",
}
_SINGLE = {
    "p": "bmp", "b": "bmp", "m": "bmp", "f": "fv", "v": "fv",
    "t": "tdn", "d": "tdn", "n": "tdn", "l": "tdn",
    "k": "kg", "g": "kg", "c": "kg", "q": "kg",
    "s": "sz", "z": "sz", "r": "r",
    "a": "open", "e": "wide", "i": "wide", "o": "round", "u": "round",
    "w": "round", "h": "open", "y": "wide",
}


def _grapheme_visemes(word: str) -> list[str]:
    text = "".join(ch for ch in str(word).lower() if ch.isalpha())
    result, index = [], 0
    while index < len(text):
        pair = text[index:index + 2]
        if pair in _DIGRAPHS:
            result.append(_DIGRAPHS[pair])
            index += 2
            continue
        char = text[index]
        if char in _SINGLE:
            result.append(_SINGLE[char])
        index += 1
    return result or ["sil"]


def build_viseme_events(word_timings: list[dict], speaker: str = "") -> list[dict]:
    """Split each word interval into estimated visual mouth cues."""
    events = []
    for word_index, item in enumerate(word_timings or []):
        token = str(item.get("word") or "").strip()
        try:
            start = max(0.0, float(item.get("start_seconds", 0)))
            end = max(start, float(item.get("end_seconds", start)))
        except (TypeError, ValueError):
            continue
        if not token or end <= start:
            continue
        visemes = _grapheme_visemes(token)
        weights = [2.0 if value in {"open", "round", "wide"} else 1.0 for value in visemes]
        total = sum(weights)
        cursor = start
        for index, (viseme, weight) in enumerate(zip(visemes, weights)):
            next_cursor = end if index == len(visemes) - 1 else cursor + (end - start) * weight / total
            events.append({
                "speaker": str(speaker or "")[:80],
                "word_index": word_index,
                "word": token,
                "viseme": viseme,
                "start_seconds": round(cursor, 3),
                "end_seconds": round(next_cursor, 3),
                "timing_type": "estimated_grapheme_from_word_timing",
            })
            cursor = next_cursor
    return events
