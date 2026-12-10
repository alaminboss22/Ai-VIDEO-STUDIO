import json
import pytest
from app.video.pipeline import parse_plan


def valid_plan():
    return {
        "title": "The Helpful Robot",
        "logline": "A small robot helps a village.",
        "language": "English",
        "format": "animated short",
        "duration_seconds": 30,
        "aspect_ratio": "9:16",
        "visual_style": "warm 3D animation",
        "characters": [{"name": "Robo", "role": "helper",
                        "appearance": "small blue robot", "voice": "gentle"}],
        "scenes": [{
            "duration_seconds": 10, "visual_description": "Robot enters the village.",
            "camera": "wide shot", "action": "waves", "dialogue": "Hello!",
            "image_prompt": "A small blue robot in a village.",
            "video_prompt": "The robot waves slowly.", "sound_design": "birds"
        }],
        "voiceover": "A new friend arrives.",
        "music_direction": "gentle uplifting instrumental",
        "render_spec": {"resolution": "1080x1920", "fps": 30,
                        "codec": "h264", "container": "mp4"}
    }


def test_parse_plan_accepts_json_and_normalizes_scene_numbers():
    result = parse_plan(json.dumps(valid_plan()))
    assert result["title"] == "The Helpful Robot"
    assert result["scenes"][0]["scene_number"] == 1
    assert result["render_spec"]["aspect_ratio"] == "9:16"


def test_parse_plan_accepts_json_markdown_fence():
    result = parse_plan("```json\n" + json.dumps(valid_plan()) + "\n```")
    assert result["scenes"][0]["video_prompt"]


@pytest.mark.parametrize("change", [
    lambda p: p.pop("scenes"),
    lambda p: p.update(duration_seconds=99999),
    lambda p: p.update(scenes=[]),
    lambda p: p.update(scenes=[{"visual_description":"missing prompts"}]),
])
def test_parse_plan_rejects_incomplete_or_out_of_bounds_output(change):
    plan = valid_plan()
    change(plan)
    with pytest.raises((ValueError, TypeError)):
        parse_plan(json.dumps(plan))
