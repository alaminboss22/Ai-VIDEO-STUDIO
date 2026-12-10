import base64
import pytest
from app.video.video_generation import _interaction_id, _decode_video, VideoProviderError


def test_interaction_id_is_validated():
    assert _interaction_id({"id": "v1_abcdefgh1234"}) == "v1_abcdefgh1234"
    with pytest.raises(VideoProviderError):
        _interaction_id({"id": "https://attacker.example/interactions/x"})


def test_video_decoder_accepts_inline_mp4_output():
    raw = b"\x00\x00\x00\x18ftypmp42" + b"video-bytes"
    encoded = base64.b64encode(raw).decode("ascii")
    interaction = {"steps": [{"type": "model_output", "content": [
        {"type": "video", "mime_type": "video/mp4", "data": encoded}
    ]}]}
    assert _decode_video(interaction) == raw


def test_video_decoder_rejects_invalid_base64():
    interaction = {"steps": [{"type": "model_output", "content": [
        {"type": "video", "data": "not-base64!"}
    ]}]}
    with pytest.raises(VideoProviderError):
        _decode_video(interaction)


def test_video_decoder_requires_model_output_video():
    with pytest.raises(VideoProviderError):
        _decode_video({"steps": [{"type": "user_input", "content": []}]})
