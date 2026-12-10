import httpx
from app.providers.healthcheck import check_provider

class FakeResponse:
    def __init__(self, status_code):
        self.status_code = status_code

def test_openai_connection_success(monkeypatch):
    monkeypatch.setattr(httpx, "get", lambda *a, **k: FakeResponse(200))
    result = check_provider("openai", "sk-test-key-123456")
    assert result.ok is True
    assert result.status == "connected"

def test_gemini_invalid_key(monkeypatch):
    monkeypatch.setattr(httpx, "get", lambda *a, **k: FakeResponse(401))
    result = check_provider("google_gemini", "test-key-123456")
    assert result.ok is False
    assert result.status == "invalid_credentials"

def test_unsupported_provider_does_not_make_request(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("No request should be made")
    monkeypatch.setattr(httpx, "get", fail)
    result = check_provider("anthropic", "test-key-123456")
    assert result.status == "unsupported"

def test_network_error_is_sanitized(monkeypatch):
    def fail(*args, **kwargs):
        raise httpx.ConnectError("secret must not appear")
    monkeypatch.setattr(httpx, "get", fail)
    result = check_provider("openai", "test-key-123456")
    assert result.status == "network_error"
    assert "secret" not in result.message
