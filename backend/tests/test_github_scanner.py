from app import github_scanner

def test_scan_repository_detects_skills_manifests_and_scripts(monkeypatch):
    class Response:
        status_code = 200
        def json(self):
            return {"tree":[
                {"type":"blob","path":"SKILL.md","sha":"a1","size":120},
                {"type":"blob","path":"tools/manifest.json","sha":"a2","size":200},
                {"type":"blob","path":"scripts/render.py","sha":"a3","size":500},
                {"type":"blob","path":"assets/image.png","sha":"a4","size":900},
                {"type":"tree","path":"scripts","sha":"a5"}
            ]}
    captured={}
    def fake_get(url, **kwargs):
        captured["url"]=url
        captured["kwargs"]=kwargs
        return Response()
    monkeypatch.setattr(github_scanner.httpx,"get",fake_get)
    result=github_scanner.scan_repository("owner/repo","feature/demo","ghp_test")
    assert [item["kind"] for item in result] == ["skill","manifest","script"]
    assert result[2]["language"] == "python"
    assert captured["kwargs"]["headers"]["Authorization"] == "Bearer ghp_test"
    assert captured["kwargs"]["follow_redirects"] is False

def test_scan_repository_rejects_invalid_repository_without_network(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("network must not be called")
    monkeypatch.setattr(github_scanner.httpx,"get",fail)
    try:
        github_scanner.scan_repository("https://example.com/owner/repo","main")
        assert False, "expected validation error"
    except github_scanner.GithubScanError as exc:
        assert "Invalid" in str(exc)

def test_scan_repository_rejects_truncated_tree(monkeypatch):
    class Response:
        status_code=200
        def json(self):
            return {"truncated":True,"tree":[]}
    monkeypatch.setattr(github_scanner.httpx,"get",lambda *a,**k:Response())
    try:
        github_scanner.scan_repository("owner/repo","main")
        assert False, "expected truncated-tree error"
    except github_scanner.GithubScanError as exc:
        assert "too large" in str(exc)
