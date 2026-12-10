"""Safe, minimal live credential checks for supported AI providers."""
from dataclasses import dataclass
import httpx

@dataclass(frozen=True)
class ProviderCheck:
    ok: bool
    status: str
    message: str
    http_status: int | None = None

TIMEOUT = httpx.Timeout(12.0, connect=5.0)

def check_provider(provider: str, api_key: str, base_url: str | None = None) -> ProviderCheck:
    """Validate credentials without returning provider response bodies or secrets."""
    if provider == "openai":
        url = "https://api.openai.com/v1/models"
        headers = {"Authorization": f"Bearer {api_key}"}
    elif provider == "google_gemini":
        url = "https://generativelanguage.googleapis.com/v1beta/models"
        headers = {"x-goog-api-key": api_key}
    else:
        return ProviderCheck(False, "unsupported", "Live connection testing is not yet available for this provider.")

    try:
        response = httpx.get(url, headers=headers, timeout=TIMEOUT, follow_redirects=False)
    except httpx.TimeoutException:
        return ProviderCheck(False, "timeout", "The provider did not respond before the 12-second timeout.")
    except httpx.RequestError:
        return ProviderCheck(False, "network_error", "Could not reach the provider. Check the server network and try again.")

    if response.status_code == 200:
        return ProviderCheck(True, "connected", "Provider credentials were accepted.", 200)
    if response.status_code in (401, 403):
        return ProviderCheck(False, "invalid_credentials", "The provider rejected the API key.", response.status_code)
    if response.status_code == 429:
        return ProviderCheck(False, "rate_limited", "The provider rate-limited this test. The key may still be valid.", 429)
    if response.status_code >= 500:
        return ProviderCheck(False, "provider_error", "The provider returned a server error. Try again later.", response.status_code)
    return ProviderCheck(False, "request_rejected", "The provider rejected the connection test request.", response.status_code)
