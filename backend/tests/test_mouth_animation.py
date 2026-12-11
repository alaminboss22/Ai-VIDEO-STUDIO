from app.video.mouth_animation import build_mouth_overlay_specs


def test_mouth_overlay_specs_offset_events_by_scene_and_dialogue_line():
    assets = [
        {"kind": "scene_dialogue_line", "index": 1, "line_index": 0,
         "speaker": "Mina", "duration_seconds": 1.0,
         "viseme_events": [{"viseme": "bmp", "start_seconds": 0.1, "end_seconds": 0.3}]},
        {"kind": "scene_dialogue_line", "index": 0, "line_index": 0,
         "speaker": "Mina", "duration_seconds": 2.0,
         "viseme_events": [{"viseme": "open", "start_seconds": 0.2, "end_seconds": 0.5}]},
    ]
    rigs = {"Mina": {"sprite_asset_ids": {"bmp": "bmp-id", "open": "open-id"},
        "x": 0.2, "y": 0.3, "width": 0.15, "height": 0.1}}
    specs = build_mouth_overlay_specs(assets, [4.0, 5.0], rigs)
    assert [(s["asset_id"], s["start"], s["end"]) for s in specs] == [
        ("open-id", 0.2, 0.5), ("bmp-id", 4.1, 4.3)]
    assert specs[0]["x"] == 0.2


def test_mouth_overlay_specs_skip_unconfigured_speakers_and_missing_sprites():
    assets = [{"kind": "scene_dialogue_line", "index": 0, "line_index": 0,
        "speaker": "Unknown", "duration_seconds": 1.0,
        "viseme_events": [{"viseme": "bmp", "start_seconds": 0, "end_seconds": 0.2}]}]
    assert build_mouth_overlay_specs(assets, [2.0], {}) == []
