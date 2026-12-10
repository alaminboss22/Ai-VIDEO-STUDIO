"""Subtitle cue generation from available speech timings.

Word timings are explicitly marked estimated until a forced aligner is integrated.
This module never presents duration-weighted estimates as acoustic alignment.
"""
from __future__ import annotations

import html
import re


def _timestamp(seconds: float, separator: str) -> str:
    value = max(0, int(round(float(seconds or 0) * 1000)))
    hours, value = divmod(value, 3_600_000)
    minutes, value = divmod(value, 60_000)
    whole, millis = divmod(value, 1000)
    return f"{hours:02d}:{minutes:02d}:{whole:02d}{separator}{millis:03d}"


def _dialogue_offsets(assets: list[dict], scene_durations: list[float]):
    dialogue = sorted(
        (a for a in assets if a.get("kind") in {"scene_dialogue_line", "scene_dialogue"}),
        key=lambda a: (int(a.get("index", 0)), int(a.get("line_index", 0))),
    )
    offsets = []
    current_scene, line_cursor = -1, 0.0
    for item in dialogue:
        if not scene_durations:
            continue
        scene = max(0, min(len(scene_durations) - 1, int(item.get("index", 0))))
        if scene != current_scene:
            current_scene = scene
            line_cursor = 0.0
        offsets.append((item, sum(scene_durations[:scene]) + line_cursor))
        if item.get("kind") == "scene_dialogue_line":
            line_cursor += max(0.0, float(item.get("duration_seconds") or 0.0))
    return offsets


def _group_words(words: list[dict], offset: float, max_chars: int = 42, max_words: int = 7):
    cues, group = [], []
    chars = 0
    for word in words:
        token = str(word.get("word") or "").strip()
        if not token:
            continue
        start = max(0.0, float(word.get("start_seconds") or 0.0))
        end = max(start + 0.08, float(word.get("end_seconds") or start + 0.2))
        if group and (len(group) >= max_words or chars + len(token) + 1 > max_chars):
            cues.append({"start": offset + group[0]["start"], "end": offset + group[-1]["end"],
                         "text": " ".join(x["word"] for x in group)})
            group, chars = [], 0
        group.append({"word": token, "start": start, "end": end})
        chars += len(token) + (1 if len(group) > 1 else 0)
    if group:
        cues.append({"start": offset + group[0]["start"], "end": offset + group[-1]["end"],
                     "text": " ".join(x["word"] for x in group)})
    return cues


def build_subtitle_cues(assets: list[dict], scene_durations: list[float]):
    """Return chronological subtitle cues; all supplied word timing remains provenance-tagged."""
    cues = []
    for item in assets:
        kind = item.get("kind")
        if kind == "voiceover":
            offset = 0.0
        elif kind in {"scene_dialogue_line", "scene_dialogue"}:
            offset = None
        else:
            continue
        if kind != "voiceover":
            continue
        timings = item.get("word_timings") or []
        if timings:
            cues.extend(_group_words(timings, offset))
        elif item.get("transcript") and float(item.get("duration_seconds") or 0) > 0:
            cues.append({"start": 0.0, "end": float(item["duration_seconds"]),
                         "text": str(item["transcript"]).strip()[:500]})

    for item, offset in _dialogue_offsets(assets, scene_durations):
        timings = item.get("word_timings") or []
        if timings:
            cues.extend(_group_words(timings, offset))
        elif item.get("transcript") and float(item.get("duration_seconds") or 0) > 0:
            cues.append({"start": offset, "end": offset + float(item["duration_seconds"]),
                         "text": str(item["transcript"]).strip()[:500]})

    cues = [c for c in cues if c["text"] and c["end"] > c["start"]]
    cues.sort(key=lambda c: (c["start"], c["end"]))
    return cues


def render_srt(cues: list[dict]) -> str:
    blocks = []
    for index, cue in enumerate(cues, 1):
        text = re.sub(r"\s+", " ", str(cue["text"])).strip()
        blocks.append(f"{index}\n{_timestamp(cue['start'], ',')} --> {_timestamp(cue['end'], ',')}\n{text}")
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def render_vtt(cues: list[dict]) -> str:
    blocks = ["WEBVTT", ""]
    for cue in cues:
        text = html.escape(re.sub(r"\s+", " ", str(cue["text"])).strip())
        blocks.append(f"{_timestamp(cue['start'], '.')} --> {_timestamp(cue['end'], '.')}\n{text}\n")
    return "\n".join(blocks).rstrip() + "\n"
