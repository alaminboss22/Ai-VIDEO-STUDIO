from app.video.render import _timeline_audio


def test_dialogue_timeline_offsets_follow_scene_and_line_order():
    assets = [
        {"kind": "scene_dialogue_line", "index": 1, "line_index": 1, "duration_seconds": 1.5},
        {"kind": "scene_dialogue_line", "index": 0, "line_index": 1, "duration_seconds": 2.0},
        {"kind": "scene_dialogue_line", "index": 0, "line_index": 0, "duration_seconds": 1.0},
    ]
    offsets = _timeline_audio(assets, [5.0, 7.0])
    assert [(item["index"], item["line_index"], round(offset, 2))
            for item, offset in offsets] == [(0, 0, 0.0), (0, 1, 1.0), (1, 1, 12.0)]


def test_dialogue_timeline_handles_empty_scenes():
    offsets = _timeline_audio(
        [{"kind": "scene_dialogue_line", "index": 1, "line_index": 0,
          "duration_seconds": 2.25}],
        [4.0, 6.0],
    )
    assert offsets[0][1] == 4.0
