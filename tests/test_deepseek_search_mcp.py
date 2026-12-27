"""DeepSeek Search MCP server: offline contract tests (no network, no SDK)."""

import importlib.util
import io
import json
import sys
import tomllib
from pathlib import Path
from urllib.error import HTTPError, URLError

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "canonical" / "scripts" / "deepseek_search_mcp.py"
FAKE_KEY = "sk-UNITTEST"


def _load():
    spec = importlib.util.spec_from_file_location("deepseek_search_mcp", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


mcp_mod = _load()


class _Response:
    def __init__(self, payload):
        self._payload = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")

    def read(self):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _Http:
    def __init__(self, monkeypatch):
        self.requests = []
        self.reply = {"results": []}
        self.error = None
        monkeypatch.setattr(mcp_mod, "urlopen", self)

    def __call__(self, request, timeout):
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return _Response(self.reply)


@pytest.fixture(autouse=True)
def _no_key_in_the_environment(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("DEEPSEEK_SECRETS_FILE", raising=False)


@pytest.fixture
def http(monkeypatch):
    return _Http(monkeypatch)


def _http_error(code, body):
    return HTTPError("https://api.deepseek.com/v1/tools/search", code, "reason", {}, io.BytesIO(body))


def test_module_loads_without_the_sdk():
    assert not [name for name in sys.modules if name == "mcp" or name.startswith("mcp.")]


def test_inline_metadata_pins_every_dependency_to_a_major():
    lines = SCRIPT.read_text(encoding="utf-8").splitlines()
    start = lines.index("# /// script")
    end = lines.index("# ///", start + 1)
    block = "\n".join(line[2:] for line in lines[start + 1:end])
    metadata = tomllib.loads(block)
    assert metadata["dependencies"], "the script must declare its own dependencies"
    assert all("<" in spec for spec in metadata["dependencies"]), metadata["dependencies"]


def test_search_description_only_advertises_probed_operators():
    for operator in ("site:", "after:", "before:", "-word"):
        assert operator in mcp_mod.SEARCH_DESCRIPTION
    assert "lang:" not in mcp_mod.SEARCH_DESCRIPTION


def test_api_key_env_wins_over_secrets_file(monkeypatch, tmp_path):
    secrets = tmp_path / "secrets.env"
    secrets.write_text("GLM_TOKEN=other\nDEEPSEEK_API_KEY=sk-FILE\n", encoding="utf-8", newline="\n")
    monkeypatch.setenv("DEEPSEEK_SECRETS_FILE", str(secrets))
    monkeypatch.setenv("DEEPSEEK_API_KEY", " sk-ENV ")
    assert mcp_mod.load_api_key() == "sk-ENV"


def test_api_key_read_from_secrets_file(monkeypatch, tmp_path):
    secrets = tmp_path / "secrets.env"
    secrets.write_text("# comment\nGLM_TOKEN = 'other'\nDEEPSEEK_API_KEY = \"sk-FILE\"\n", encoding="utf-8",
                       newline="\n")
    monkeypatch.setenv("DEEPSEEK_SECRETS_FILE", str(secrets))
    assert mcp_mod.load_api_key() == "sk-FILE"


@pytest.mark.parametrize("content", ["GLM_TOKEN=other\n", "DEEPSEEK_API_KEY=\n"])
def test_api_key_missing_is_a_clear_error(monkeypatch, tmp_path, content):
    secrets = tmp_path / "secrets.env"
    secrets.write_text(content, encoding="utf-8", newline="\n")
    monkeypatch.setenv("DEEPSEEK_SECRETS_FILE", str(secrets))
    with pytest.raises(mcp_mod.DeepSeekError, match="not configured on this device"):
        mcp_mod.load_api_key()


def test_unreadable_secrets_file_is_a_clear_error(monkeypatch, tmp_path):
    monkeypatch.setenv("DEEPSEEK_SECRETS_FILE", str(tmp_path / "absent.env"))
    with pytest.raises(mcp_mod.DeepSeekError, match="cannot read DEEPSEEK_SECRETS_FILE"):
        mcp_mod.load_api_key()


def test_search_posts_query_count_and_need_content(http, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", FAKE_KEY)
    mcp_mod.run_search("  示例公司 新闻稿 site:example.com ", count=7, need_content=True)
    (request,) = http.requests
    assert request.full_url == "https://api.deepseek.com/v1/tools/search"
    assert request.get_method() == "POST"
    assert request.get_header("Authorization") == f"Bearer {FAKE_KEY}"
    assert request.get_header("Content-type") == "application/json"
    assert json.loads(request.data) == {
        "query": "示例公司 新闻稿 site:example.com", "count": 7, "need_content": True}


def test_base_url_override_is_honoured(http, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", FAKE_KEY)
    monkeypatch.setenv("DEEPSEEK_BASE_URL", "https://proxy.invalid/api/")
    mcp_mod.run_search("q")
    assert http.requests[0].full_url == "https://proxy.invalid/api/v1/tools/search"


def test_search_returns_shaped_hits(monkeypatch):
    limit = mcp_mod.SEARCH_PAGE_LIMIT
    hits = [
        {"title": "with body", "url": "https://a.example/1", "date": None, "authority": 4,
         "rerank_score": 2.5, "snippet": "short", "summary": "", "site_icon": "https://icon",
         "content": "x" * (limit + 5)},
        {"title": "short body", "url": "https://a.example/2", "date": "2026-12-04T00:00:00+00:00",
         "content": "y" * 10},
        {"title": "no body", "url": "https://a.example/3", "summary": "long"},
        {"title": "zero scores", "url": "https://a.example/4", "authority": 0, "rerank_score": 0.0,
         "snippet": "least authoritative"},
    ]
    monkeypatch.setattr(mcp_mod, "post", lambda path, body: {"results": hits})
    assert mcp_mod.run_search("q") == [
        {"title": "with body", "url": "https://a.example/1", "authority": 4, "rerank_score": 2.5,
         "snippet": "short", "content": "x" * limit, "content_truncated": True},
        {"title": "short body", "url": "https://a.example/2", "date": "2026-12-04T00:00:00+00:00",
         "content": "y" * 10},
        {"title": "no body", "url": "https://a.example/3", "summary": "long"},
        {"title": "zero scores", "url": "https://a.example/4", "authority": 0, "rerank_score": 0.0,
         "snippet": "least authoritative"},
    ]


def test_empty_results_come_back_as_an_empty_list(monkeypatch):
    monkeypatch.setattr(mcp_mod, "post", lambda path, body: {"results": []})
    assert mcp_mod.run_search("q") == []


@pytest.mark.parametrize("query,count", [("", 10), ("   ", 10), ("q", 0), ("q", 51)])
def test_search_rejects_bad_input_before_calling_the_api(http, monkeypatch, query, count):
    monkeypatch.setenv("DEEPSEEK_API_KEY", FAKE_KEY)
    with pytest.raises(mcp_mod.DeepSeekError):
        mcp_mod.run_search(query, count)
    assert http.requests == []


def test_fetch_returns_markdown_and_reports_truncation(http, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", FAKE_KEY)
    http.reply = {"title": "公告", "content": "正" * 30}
    assert mcp_mod.run_fetch("https://a.example/x", max_chars=20) == {
        "url": "https://a.example/x", "title": "公告", "content": "正" * 20, "truncated": True}
    (request,) = http.requests
    assert request.full_url == "https://api.deepseek.com/v1/tools/fetch"
    assert json.loads(request.data) == {"url": "https://a.example/x"}


def test_fetch_keeps_a_short_page_whole(http, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", FAKE_KEY)
    http.reply = {"title": "", "content": "abc"}
    assert mcp_mod.run_fetch("https://a.example/x") == {
        "url": "https://a.example/x", "title": "", "content": "abc", "truncated": False}


def test_fetch_rejects_non_http_urls_before_calling_the_api(http, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", FAKE_KEY)
    with pytest.raises(mcp_mod.DeepSeekError, match="must start with http"):
        mcp_mod.run_fetch("file:///etc/passwd")
    assert http.requests == []


def test_fetch_accepts_an_uppercase_scheme(http, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", FAKE_KEY)
    mcp_mod.run_fetch("HTTPS://a.example/x")
    assert len(http.requests) == 1


def test_invalid_base_url_is_reported_as_an_endpoint_error(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", FAKE_KEY)
    monkeypatch.setenv("DEEPSEEK_BASE_URL", "not a url")
    with pytest.raises(mcp_mod.DeepSeekError,
                       match="cannot call the DeepSeek API endpoint: unknown url type"):
        mcp_mod.run_search("q")


def test_api_error_shows_status_and_message_but_never_the_key(http, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", FAKE_KEY)
    body = json.dumps({"error": {"message": f"rejected {FAKE_KEY}", "type": "invalid_request_error"}}).encode("utf-8")
    http.error = _http_error(400, body)
    with pytest.raises(mcp_mod.DeepSeekError) as info:
        mcp_mod.run_search("q")
    assert str(info.value) == "DeepSeek API HTTP 400: rejected <redacted>"


def test_api_error_without_a_json_body_falls_back_to_the_reason(http, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", FAKE_KEY)
    http.error = _http_error(502, b"<html>bad gateway</html>")
    with pytest.raises(mcp_mod.DeepSeekError, match=r"DeepSeek API HTTP 502: reason"):
        mcp_mod.run_search("q")


@pytest.mark.parametrize("failure,expected", [
    (URLError("connection reset"), "DeepSeek API unreachable: connection reset"),
    (TimeoutError(), "DeepSeek API timed out after 90s"),
])
def test_transport_failures_are_reported(http, monkeypatch, failure, expected):
    monkeypatch.setenv("DEEPSEEK_API_KEY", FAKE_KEY)
    http.error = failure
    with pytest.raises(mcp_mod.DeepSeekError) as info:
        mcp_mod.run_search("q")
    assert str(info.value) == expected


def test_non_json_success_body_is_reported(http, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", FAKE_KEY)
    http.reply = b"<html>not the api</html>"
    with pytest.raises(mcp_mod.DeepSeekError, match="is not JSON"):
        mcp_mod.run_search("q")
