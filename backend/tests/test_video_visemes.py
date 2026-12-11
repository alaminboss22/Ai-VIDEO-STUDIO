from app.video.visemes import build_viseme_events


def test_viseme_events_are_bounded_by_word_alignment():
    words = [
        {"word": "Mom", "start_seconds": 0.2, "end_seconds": 0.8,
         "timing_type": "forced_alignment"},
        {"word": "fish", "start_seconds": 0.9, "end_seconds": 1.5,
         "timing_type": "estimated"},
    ]
    events = build_viseme_events(words, speaker="Mina")
    assert events
    assert events[0]["viseme"] == "bmp"
    assert events[0]["speaker"] == "Mina"
    assert min(e["start_seconds"] for e in events if e["word_index"] == 0) == 0.2
    assert max(e["end_seconds"] for e in events if e["word_index"] == 0) == 0.8
    assert all(e["end_seconds"] > e["start_seconds"] for e in events)


def test_viseme_events_skip_invalid_and_empty_words():
    events = build_viseme_events([
        {"word": "", "start_seconds": 0, "end_seconds": 1},
        {"word": "bad", "start_seconds": 1, "end_seconds": 1},
        {"word": "Hi!", "start_seconds": 0.1, "end_seconds": 0.4},
    ])
    assert len(events) == 2
    assert {e["viseme"] for e in events} == {"open", "wide"}
