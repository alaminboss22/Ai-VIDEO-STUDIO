import httpx
import pytest
from app.agent.runtime import generate_text, ProviderError

def test_openai_adapter_parses_response(monkeypatch):
    def handler(request):
        assert request.headers["Authorization"] == "Bearer test-secret"
        assert request.url.host == "api.openai.com"
        return httpx.Response(200, json={
            "choices":[{"message":{"content":"A useful answer"}}],
            "usage":{"prompt_tokens":12,"completion_tokens":8}
        })
    monkeypatch.setattr(httpx, "post", lambda *a, **kw: httpx.Client(transport=httpx.MockTransport(handler)).post(*a, **kw))
    result=generate_text("openai","test-secret","gpt-test",[{"role":"user","content":"Hello"}])
    assert result.text=="A useful answer"
    assert result.input_units==12
    assert result.output_units==8

def test_gemini_adapter_parses_response(monkeypatch):
    def handler(request):
        assert request.headers["x-goog-api-key"] == "test-secret"
        return httpx.Response(200,json={
            "candidates":[{"content":{"parts":[{"text":"Hello "},{"text":"there"}]}}],
            "usageMetadata":{"promptTokenCount":3,"candidatesTokenCount":4}
        })
    monkeypatch.setattr(httpx, "post", lambda *a, **kw: httpx.Client(transport=httpx.MockTransport(handler)).post(*a, **kw))
    result=generate_text("google_gemini","test-secret","gemini-test",[{"role":"user","content":"Hello"}])
    assert result.text=="Hello there"
    assert result.output_units==4

def test_provider_errors_do_not_expose_response_body(monkeypatch):
    def handler(request):
        return httpx.Response(401,text="secret diagnostic payload")
    monkeypatch.setattr(httpx, "post", lambda *a, **kw: httpx.Client(transport=httpx.MockTransport(handler)).post(*a, **kw))
    with pytest.raises(ProviderError) as exc:
        generate_text("openai","test-secret","gpt-test",[{"role":"user","content":"Hello"}])
    assert "secret diagnostic" not in str(exc.value)
