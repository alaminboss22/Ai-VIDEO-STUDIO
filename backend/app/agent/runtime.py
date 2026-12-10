"""Bounded text-generation adapters. Provider credentials never leave the server."""
from dataclasses import dataclass
import httpx

TIMEOUT = httpx.Timeout(45.0, connect=8.0)
MAX_OUTPUT_TOKENS = 4096

@dataclass(frozen=True)
class GenerationResult:
    text: str
    provider: str
    model: str
    input_units: int = 0
    output_units: int = 0

class ProviderError(Exception):
    def __init__(self, message: str, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable

def generate_text(provider: str, api_key: str, model: str, messages: list[dict],
                  reasoning_level: str = "medium") -> GenerationResult:
    """Call a supported text provider with a fixed, bounded request."""
    if provider == "openai":
        body = {
            "model": model,
            "messages": messages,
            "max_completion_tokens": MAX_OUTPUT_TOKENS,
        }
        # reasoning_effort is supported by OpenAI reasoning model families,
        # not by every chat-completions model.
        if model.lower().startswith(("o1", "o3", "o4", "gpt-5")):
            body["reasoning_effort"] = reasoning_level
        try:
            response = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json=body, timeout=TIMEOUT, follow_redirects=False,
            )
        except httpx.TimeoutException as exc:
            raise ProviderError("OpenAI request timed out.", True) from exc
        except httpx.RequestError as exc:
            raise ProviderError("Could not reach OpenAI.", True) from exc
        if response.status_code == 429 or response.status_code >= 500:
            raise ProviderError("OpenAI is temporarily unavailable or rate-limited.", True)
        if response.status_code in (401, 403):
            raise ProviderError("OpenAI rejected the configured API key.")
        if response.status_code >= 400:
            raise ProviderError("OpenAI rejected the model or request.")
        try:
            data = response.json()
            text = data["choices"][0]["message"]["content"]
            usage = data.get("usage") or {}
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError("OpenAI returned an unexpected response.") from exc
        if not isinstance(text, str) or not text.strip():
            raise ProviderError("OpenAI returned an empty response.")
        return GenerationResult(text.strip(), provider, model,
                                int(usage.get("prompt_tokens", 0) or 0),
                                int(usage.get("completion_tokens", 0) or 0))

    if provider == "google_gemini":
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        contents = []
        system_parts = []
        for item in messages:
            role = item.get("role")
            text = item.get("content", "")
            if role == "system":
                system_parts.append(text)
            else:
                contents.append({"role": "model" if role == "assistant" else "user",
                                 "parts": [{"text": text}]})
        generation_config = {"maxOutputTokens": MAX_OUTPUT_TOKENS}
        # Gemini 2.5 models expose a thinking budget; avoid sending this
        # model-specific field to models that do not advertise that family.
        if "2.5" in model.lower():
            generation_config["thinkingConfig"] = {
                "thinkingBudget": {"low": 1024, "medium": 8192, "high": 16384}.get(reasoning_level, 8192)
            }
        body = {"contents": contents, "generationConfig": generation_config}
        if system_parts:
            body["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}
        try:
            response = httpx.post(
                url, headers={"x-goog-api-key": api_key},
                json=body, timeout=TIMEOUT, follow_redirects=False,
            )
        except httpx.TimeoutException as exc:
            raise ProviderError("Google Gemini request timed out.", True) from exc
        except httpx.RequestError as exc:
            raise ProviderError("Could not reach Google Gemini.", True) from exc
        if response.status_code == 429 or response.status_code >= 500:
            raise ProviderError("Google Gemini is temporarily unavailable or rate-limited.", True)
        if response.status_code in (401, 403):
            raise ProviderError("Google Gemini rejected the configured API key.")
        if response.status_code >= 400:
            raise ProviderError("Google Gemini rejected the model or request.")
        try:
            data = response.json()
            text = "".join(part.get("text", "") for part in data["candidates"][0]["content"]["parts"])
            usage = data.get("usageMetadata") or {}
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError("Google Gemini returned an unexpected response.") from exc
        if not text.strip():
            raise ProviderError("Google Gemini returned an empty or blocked response.")
        return GenerationResult(text.strip(), provider, model,
                                int(usage.get("promptTokenCount", 0) or 0),
                                int(usage.get("candidatesTokenCount", 0) or 0))

    raise ProviderError("This provider does not have a text-generation adapter.")
