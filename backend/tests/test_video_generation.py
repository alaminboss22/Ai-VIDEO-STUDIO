import pytest
from app.video.video_generation import _operation_name, _video_uri, VideoProviderError


def test_veo_operation_name_is_restricted_to_operation_path():
    assert _operation_name({"name": "operations/abc-123"}) == "operations/abc-123"
    with pytest.raises(VideoProviderError):
        _operation_name({"name": "https://attacker.example/operations/abc"})


def test_veo_video_uri_requires_google_https_host():
    operation = {"response": {"generateVideoResponse": {
        "generatedSamples": [{"video": {"uri": "https://generativelanguage.googleapis.com/v1beta/files/abc"}}]
    }}}
    assert _video_uri(operation).startswith("https://generativelanguage.googleapis.com/")
    operation["response"]["generateVideoResponse"]["generatedSamples"][0]["video"]["uri"] = "https://evil.example/video.mp4"
    with pytest.raises(VideoProviderError):
        _video_uri(operation)


def test_veo_video_uri_rejects_missing_video():
    with pytest.raises(VideoProviderError):
        _video_uri({"done": True, "response": {}})
