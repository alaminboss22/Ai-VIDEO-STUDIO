"""Fetch an approved GitHub blob by immutable SHA with strict size/type checks."""
import base64
import re
import httpx

MAX_BLOB_BYTES = 256 * 1024

class GithubSourceError(RuntimeError):
    pass

def fetch_approved_python_source(full_name: str, blob_sha: str, token: str = "") -> bytes:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", full_name):
        raise GithubSourceError("Invalid repository name")
    if not re.fullmatch(r"[a-fA-F0-9]{40,64}", blob_sha):
        raise GithubSourceError("Invalid Git blob SHA")
    headers = {"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28"}
    if token:
        headers["Authorization"] = "Bearer " + token
    url = "https://api.github.com/repos/" + full_name + "/git/blobs/" + blob_sha
    try:
        response = httpx.get(url, headers=headers, timeout=httpx.Timeout(15.0, connect=5.0),
                             follow_redirects=False)
    except httpx.HTTPError as exc:
        raise GithubSourceError("GitHub source could not be fetched") from exc
    if response.status_code != 200:
        raise GithubSourceError("GitHub source is unavailable")
    try:
        payload = response.json()
        if str(payload.get("sha", "")).lower() != blob_sha.lower():
            raise ValueError("blob SHA mismatch")
        if payload.get("encoding") != "base64":
            raise ValueError("unexpected encoding")
        size = int(payload.get("size", -1))
        if size < 0 or size > MAX_BLOB_BYTES:
            raise ValueError("invalid size")
        content = base64.b64decode(payload.get("content", ""), validate=False)
    except (ValueError, TypeError, KeyError) as exc:
        raise GithubSourceError("GitHub returned invalid source data") from exc
    if len(content) != size or len(content) > MAX_BLOB_BYTES:
        raise GithubSourceError("GitHub source size did not match its metadata")
    return content
