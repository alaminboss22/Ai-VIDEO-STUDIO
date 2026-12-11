"""Build FFmpeg overlay specifications for configured character mouth sprites."""
from __future__ import annotations


def build_mouth_overlay_specs(assets: list[dict], scene_durations: list[float],
                              rigs: dict) -> list[dict]:
    if not scene_durations or not isinstance(rigs, dict):
        return []
    scene_starts = []
    cursor = 0.0
    for duration in scene_durations:
        scene_starts.append(cursor)
        cursor += max(0.0, float(duration))
    dialogue = sorted(
        (a for a in assets if a.get("kind") == "scene_dialogue_line"),
        key=lambda a: (int(a.get("index", 0)), int(a.get("line_index", 0))),
    )
    line_offsets = {}
    line_cursor_by_scene = {}
    for item in dialogue:
        scene = int(item.get("index", 0))
        if scene < 0 or scene >= len(scene_starts):
            continue
        line_cursor = line_cursor_by_scene.get(scene, 0.0)
        line_offsets[(scene, int(item.get("line_index", 0)))] = scene_starts[scene] + line_cursor
        line_cursor_by_scene[scene] = line_cursor + max(0.0, float(item.get("duration_seconds") or 0))

    result = []
    for item in dialogue:
        speaker = str(item.get("speaker") or "")
        rig = rigs.get(speaker)
        if not isinstance(rig, dict):
            continue
        sprites = rig.get("sprite_asset_ids") or {}
        scene, line = int(item.get("index", 0)), int(item.get("line_index", 0))
        offset = line_offsets.get((scene, line))
        if offset is None:
            continue
        for event in item.get("viseme_events") or []:
            viseme = str(event.get("viseme") or "sil")
            sprite_id = sprites.get(viseme) or sprites.get("sil")
            if not sprite_id:
                continue
            try:
                start = offset + max(0.0, float(event.get("start_seconds", 0)))
                end = offset + max(0.0, float(event.get("end_seconds", 0)))
            except (TypeError, ValueError):
                continue
            if end <= start or start >= cursor:
                continue
            result.append({
                "asset_id": sprite_id, "start": round(start, 3),
                "end": round(min(end, cursor), 3),
                "x": float(rig["x"]), "y": float(rig["y"]),
                "width": float(rig["width"]), "height": float(rig["height"]),
                "speaker": speaker, "viseme": viseme,
            })
    return result
