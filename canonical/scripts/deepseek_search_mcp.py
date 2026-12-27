#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["mcp>=2.3,<3"]
# ///
"""MCP server exposing DeepSeek's web Search and Fetch APIs as agent tools.

Run: uv run deepseek_search_mcp.py (dependencies are declared in the block above).
Config: DEEPSEEK_API_KEY, or DEEPSEEK_SECRETS_FILE naming a KEY=VALUE file that holds it;
DEEPSEEK_BASE_URL (default https://api.deepseek.com).
Cost: DeepSeek bills every request that returns results; empty and failed ones are free.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

DEFAULT_BASE_URL = "https://api.deepseek.com"
DEFAULT_TIMEOUT_SECONDS = 90
SEARCH_PAGE_LIMIT = 3000
FETCH_PAGE_LIMIT = 20000

SERVER_INSTRUCTIONS = (
    "Web search and page fetch on DeepSeek's Search and Fetch APIs. Results are the API's own "
    "structured output; verify anything decision-relevant by opening the source."
)

SEARCH_DESCRIPTION = (
    "Search the web through DeepSeek's Search API and return the raw hits: direct link, date, "
    "site_name, authority, rerank_score and a model-oriented summary each - no model-written digest. "
    "Operators inside `query`: `site:example.com` restricts to that domain (strict); "
    "`after:2026-12-01` / `before:` bound the publish date and silently drop pages that carry no "
    "date (some PDF filings - read the date from the URL path instead); `\"exact phrase\"` keeps only "
    "hits containing the phrase; `-word` drops hits containing the word. Prefer it over native "
    "WebSearch whenever sources must be restricted or dated (filings, exchange disclosures, news "
    "inside a window). Every call that returns results is billed; empty results are free. Set "
    "need_content to add page-body excerpts."
)

FETCH_DESCRIPTION = (
    "Fetch one URL through DeepSeek's Fetch API and return the page as Markdown (title, content). "
    "Runs on DeepSeek's servers, so it reads pages this machine cannot reach; PDF links failed "
    "with 404 in testing - download those locally instead. Every call that returns content is billed."
)


class DeepSeekError(Exception):
    """A failure the caller can act on; the message never carries the API key."""


def _value_from_file(path: Path, name: str) -> str:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as error:
        raise DeepSeekError(f"cannot read DEEPSEEK_SECRETS_FILE {path}: {error.strerror}") from None
    for line in lines:
        key, separator, value = line.partition("=")
        if separator and key.strip() == name:
            return value.strip().strip("\"'")
    return ""


def load_api_key() -> str:
    key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if key:
        return key
    secrets_file = os.environ.get("DEEPSEEK_SECRETS_FILE", "").strip()
    if secrets_file:
        key = _value_from_file(Path(secrets_file), "DEEPSEEK_API_KEY")
        if key:
            return key
    raise DeepSeekError(
        "DEEPSEEK_API_KEY is not configured on this device: set DEEPSEEK_API_KEY, or point "
        "DEEPSEEK_SECRETS_FILE at a KEY=VALUE file that holds it"
    )


def _http_error(error: HTTPError, api_key: str) -> str:
    try:
        message = json.loads(error.read())["error"]["message"]
    except (ValueError, KeyError, TypeError):
        message = str(error.reason)
    return f"DeepSeek API HTTP {error.code}: {message}".replace(api_key, "<redacted>")


def post(path: str, body: dict) -> dict:
    api_key = load_api_key()
    base_url = os.environ.get("DEEPSEEK_BASE_URL", "").strip() or DEFAULT_BASE_URL
    try:
        request = Request(
            base_url.rstrip("/") + path,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=DEFAULT_TIMEOUT_SECONDS) as response:
            body = response.read()
    except HTTPError as error:
        raise DeepSeekError(_http_error(error, api_key)) from None
    except URLError as error:
        raise DeepSeekError(f"DeepSeek API unreachable: {error.reason}") from None
    except TimeoutError:
        raise DeepSeekError(f"DeepSeek API timed out after {DEFAULT_TIMEOUT_SECONDS}s") from None
    except ValueError as error:
        raise DeepSeekError(f"cannot call the DeepSeek API endpoint: {error}") from None
    try:
        return json.loads(body)
    except ValueError:
        raise DeepSeekError("DeepSeek API returned a body that is not JSON") from None


SEARCH_FIELDS = ("title", "url", "date", "site_name", "authority", "rerank_score", "snippet", "summary")


def _search_hit(item: dict) -> dict:
    hit = {name: item[name] for name in SEARCH_FIELDS if item.get(name) not in (None, "")}
    content = item.get("content") or ""
    if content:
        hit["content"] = content[:SEARCH_PAGE_LIMIT]
        if len(content) > SEARCH_PAGE_LIMIT:
            hit["content_truncated"] = True
    return hit


def run_search(query: str, count: int = 10, need_content: bool = False) -> list[dict]:
    query = query.strip()
    if not query:
        raise DeepSeekError("query must not be empty")
    if not 1 <= count <= 50:
        raise DeepSeekError("count must be between 1 and 50")
    payload = post("/v1/tools/search", {"query": query, "count": count, "need_content": need_content})
    return [_search_hit(item) for item in payload.get("results") or []]


def run_fetch(url: str, max_chars: int = FETCH_PAGE_LIMIT) -> dict:
    url = url.strip()
    if not url.lower().startswith(("http://", "https://")):
        raise DeepSeekError("url must start with http:// or https://")
    payload = post("/v1/tools/fetch", {"url": url})
    content = payload.get("content") or ""
    return {
        "url": url,
        "title": payload.get("title") or "",
        "content": content[:max_chars],
        "truncated": len(content) > max_chars,
    }


def _render(payload) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=1)


def build_server():
    from mcp.server.mcpserver import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError

    server = MCPServer("deepseek-search", instructions=SERVER_INSTRUCTIONS)

    @server.tool(description=SEARCH_DESCRIPTION)
    def search(query: str, count: int = 10, need_content: bool = False) -> str:
        try:
            return _render(run_search(query, count, need_content))
        except DeepSeekError as error:
            raise ToolError(str(error)) from None

    @server.tool(description=FETCH_DESCRIPTION)
    def fetch(url: str, max_chars: int = FETCH_PAGE_LIMIT) -> str:
        try:
            return _render(run_fetch(url, max_chars))
        except DeepSeekError as error:
            raise ToolError(str(error)) from None

    return server


if __name__ == "__main__":
    build_server().run(transport="stdio")
