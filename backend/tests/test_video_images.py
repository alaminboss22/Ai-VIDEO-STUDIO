import base64
import pytest
from app.video.image_generation import _decode_image, ImageProviderError
from app.video.images import _build_image_tasks


def test_image_decoder_accepts_png_signature():
    raw = b"\x89PNG\r\n\x1a\n" + b"test-image-data"
    decoded, mime, suffix = _decode_image(base64.b64encode(raw).decode())
    assert decoded == raw
    assert mime == "image/png"
    assert suffix == ".png"


def test_image_decoder_rejects_non_image_bytes():
    encoded = base64.b64encode(b"not an image").decode()
    with pytest.raises(ImageProviderError):
        _decode_image(encoded)


def test_image_decoder_rejects_invalid_base64():
    with pytest.raises(ImageProviderError):
        _decode_image("%%%not-base64%%%")


def test_image_tasks_create_character_reference_then_scene_frames():
    plan = {
        "visual_style": "stylized 3D animation",
        "characters": [
            {"name": "Mina", "appearance": "young explorer with red scarf"},
            {"name": "Fox", "appearance": "small orange fox"},
        ],
        "scenes": [
            {"image_prompt": "Mina meets Fox in a forest"},
            {"image_prompt": "They walk toward a waterfall"},
        ],
    }
    tasks = _build_image_tasks(plan)
    assert [item[0] for item in tasks] == ["character", "character", "scene", "scene"]
    assert "red scarf" in tasks[0][3]
    assert "Mina meets Fox" in tasks[2][3]


def test_image_task_count_is_bounded():
    plan = {"visual_style": "animation",
            "characters": [{"name": str(i), "appearance": "character"} for i in range(10)],
            "scenes": [{"image_prompt": "scene"} for _ in range(20)]}
    assert len(_build_image_tasks(plan)) == 12
