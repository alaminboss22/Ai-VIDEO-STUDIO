from app.video.subtitles import build_subtitle_cues, render_srt, render_vtt


def test_dialogue_subtitles_follow_scene_and_line_timeline():
    assets = [
        {"kind": "scene_dialogue_line", "index": 0, "line_index": 0,
         "duration_seconds": 2.0, "transcript": "Hello there",
         "word_timings": [
             {"word": "Hello", "start_seconds": 0.0, "end_seconds": 0.8},
             {"word": "there", "start_seconds": 0.8, "end_seconds": 1.8},
         ]},
        {"kind": "scene_dialogue_line", "index": 1, "line_index": 0,
         "duration_seconds": 2.0, "transcript": "Welcome back",
         "word_timings": [
             {"word": "Welcome", "start_seconds": 0.0, "end_seconds": 0.9},
             {"word": "back", "start_seconds": 0.9, "end_seconds": 1.7},
         ]},
    ]
    cues = build_subtitle_cues(assets, [4.0, 5.0])
    assert cues[0]["start"] == 0.0
    assert cues[-1]["start"] == 4.0
    assert cues[-1]["text"] == "Welcome back"


def test_narration_subtitles_and_srt_vtt_formats():
    assets = [{"kind": "voiceover", "duration_seconds": 2.0,
        "transcript": "A small story begins",
        "word_timings": [
            {"word": "A", "start_seconds": 0.0, "end_seconds": 0.2},
            {"word": "small", "start_seconds": 0.2, "end_seconds": 0.8},
            {"word": "story", "start_seconds": 0.8, "end_seconds": 1.3},
            {"word": "begins", "start_seconds": 1.3, "end_seconds": 1.9},
        ]}]
    cues = build_subtitle_cues(assets, [5.0])
    srt = render_srt(cues)
    vtt = render_vtt(cues)
    assert "00:00:00,000 -->" in srt
    assert "WEBVTT" in vtt
    assert "A small story begins" in srt


def test_subtitle_cues_are_sorted_and_empty_for_missing_timing():
    assets = [
        {"kind": "scene_dialogue_line", "index": 1, "line_index": 0,
         "duration_seconds": 1.0, "transcript": "Second scene"},
        {"kind": "scene_dialogue_line", "index": 0, "line_index": 0,
         "duration_seconds": 1.0, "transcript": "First scene"},
    ]
    cues = build_subtitle_cues(assets, [3.0, 4.0])
    assert cues[0]["text"] == "First scene"
    assert cues[1]["start"] == 3.0
    assert build_subtitle_cues([], [3.0]) == []
