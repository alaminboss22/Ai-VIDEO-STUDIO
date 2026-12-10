"""Read-only GitHub repository inventory. Never downloads or executes source files."""
import re
from urllib.parse import quote
import httpx
MAX_TREE_ENTRIES = 5000
MAX_DETECTED_TOOLS = 100
SCRIPT_EXTENSIONS = {".py":"python",".js":"javascript",".mjs":"javascript",".ts":"typescript",".sh":"shell",".bash":"shell",".ps1":"powershell",".rb":"ruby",".go":"go",".rs":"rust",".php":"php"}
SPECIAL_FILES = {"skill.md","manifest.json","tool.json","tools.json","readme.md"}
class GithubScanError(Exception):
    pass
def scan_repository(full_name: str, branch: str, token: str | None = None) -> list[dict]:
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", full_name):
        raise GithubScanError("Invalid GitHub repository name")
    if not branch or len(branch) > 100 or branch.startswith("-"):
        raise GithubScanError("Invalid repository branch")
    headers = {"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28"}
    if token:
        headers["Authorization"] = "Bearer " + token
    url = "https://api.github.com/repos/" + full_name + "/git/trees/" + quote(branch, safe="")
    try:
        response = httpx.get(url, params={"recursive":"1"}, headers=headers,
            timeout=httpx.Timeout(20.0, connect=5.0), follow_redirects=False)
    except httpx.HTTPError as exc:
        raise GithubScanError("GitHub could not be reached") from exc
    if response.status_code == 404:
        raise GithubScanError("Repository or branch was not found, or is not accessible")
    if response.status_code in (401,403):
        raise GithubScanError("GitHub access denied or API rate limit reached")
    if response.status_code != 200:
        raise GithubScanError("GitHub returned an unexpected response")
    try:
        payload = response.json()
    except ValueError as exc:
        raise GithubScanError("GitHub returned invalid repository data") from exc
    if payload.get("truncated"):
        raise GithubScanError("Repository tree is too large for a complete safe scan")
    tree = payload.get("tree")
    if not isinstance(tree,list):
        raise GithubScanError("GitHub tree response is incomplete")
    found=[]
    for item in tree[:MAX_TREE_ENTRIES]:
        if item.get("type") != "blob":
            continue
        path=item.get("path","")
        if not isinstance(path,str) or len(path)>500:
            continue
        name=path.rsplit("/",1)[-1]
        lower=name.lower()
        ext="."+name.rsplit(".",1)[-1].lower() if "." in name else ""
        if lower not in SPECIAL_FILES and ext not in SCRIPT_EXTENSIONS:
            continue
        language=SCRIPT_EXTENSIONS.get(ext,"markdown" if lower.endswith(".md") else "json")
        kind="skill" if lower=="skill.md" else "manifest" if lower in {"manifest.json","tool.json","tools.json"} else "documentation" if lower=="readme.md" else "script"
        found.append({"tool_name":name[:160],"file_path":path,"blob_sha":str(item.get("sha",""))[:64],
            "language":language,"kind":kind,"size_bytes":min(int(item.get("size",0) or 0),100000000)})
        if len(found)>=MAX_DETECTED_TOOLS:
            break
    return found
