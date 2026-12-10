from app.video.audio import _dialogue_tasks, _estimate_word_timings


def test_dialogue_tasks_assign_distinct_character_voices():
    plan = {
        "characters": [
            {"name": "Mina", "voice": "Bright young voice"},
            {"name": "Rafi", "voice": "Deep calm voice"},
        ],
        "scenes": [{"dialogue_lines": [
            {"speaker": "Mina", "text": "Hello, Rafi!", "emotion": "excited"},
            {"speaker": "Rafi", "text": "I am here.", "emotion": "calm"},
        ]}],
    }
    tasks = _dialogue_tasks(plan)
    assert [task["speaker"] for task in tasks] == ["Mina", "Rafi"]
    assert tasks[0]["voice"] != tasks[1]["voice"]
    assert tasks[0]["line_index"] == 0 and tasks[1]["line_index"] == 1


def test_legacy_scene_dialogue_remains_supported():
    tasks = _dialogue_tasks({"characters": [{"name": "Mina"}],
                             "scenes": [{"dialogue": "Welcome home."}]})
    assert len(tasks) == 1
    assert tasks[0]["speaker"] == "Mina"


def test_word_timing_is_monotonic_and_explicitly_estimated():
    items = _estimate_word_timings("Hello brave world", 3.0)
    assert len(items) == 3
    assert items[0]["start_seconds"] == 0
    assert items[-1]["end_seconds"] == 3.0
    assert all(item["timing_type"] == "estimated" for item in items)
    assert all(items[i]["end_seconds"] <= items[i + 1]["start_seconds"]
               for i in range(len(items) - 1))
