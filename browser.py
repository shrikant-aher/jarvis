"""browser.py — Playwright web browsing for JARVIS research actions."""

import re
from dataclasses import dataclass
from typing import Optional
import urllib.parse

# Module-level persistent Playwright state
_pw = None
_browser = None
_page = None

_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str


@dataclass
class PageContent:
    url: str
    title: str
    text: str


@dataclass
class ResearchResult:
    topic: str
    sources: list[PageContent]
    summary: str


def _clean_text(raw: str) -> str:
    """Collapse excessive newlines and truncate to 5000 chars."""
    cleaned = re.sub(r"\n{3,}", "\n\n", raw).strip()
    return cleaned[:5000]


def _get_page():
    """Return the singleton Playwright page, launching browser if needed."""
    global _pw, _browser, _page
    if _pw is None:
        from playwright.sync_api import sync_playwright
        _pw = sync_playwright().start()
        _browser = _pw.chromium.launch(
            headless=False,
            args=["--disable-blink-features=AutomationControlled"],
        )
    if _page is None or _page.is_closed():
        ctx = _browser.new_context(
            user_agent=_USER_AGENT,
            viewport={"width": 1280, "height": 800},
        )
        _page = ctx.new_page()
    return _page


def search(query: str) -> list[SearchResult]:
    """Search DuckDuckGo HTML endpoint. Returns top 5 results."""
    page = _get_page()
    encoded = urllib.parse.quote_plus(query)
    page.goto(f"https://html.duckduckgo.com/html/?q={encoded}", timeout=15000)
    results = []
    for el in page.query_selector_all(".result")[:5]:
        title_el = el.query_selector(".result__a")
        url_el = el.query_selector(".result__url")
        snippet_el = el.query_selector(".result__snippet")
        if not title_el:
            continue
        results.append(SearchResult(
            title=(title_el.inner_text() or "").strip(),
            url=(url_el.inner_text() if url_el else "").strip(),
            snippet=(snippet_el.inner_text() if snippet_el else "").strip(),
        ))
    return results


def visit(url: str) -> PageContent:
    """Navigate to URL and extract main text content."""
    page = _get_page()
    page.goto(url, timeout=30000, wait_until="domcontentloaded")
    title = page.title() or url
    text = ""
    for selector in ("main", "article", "[role='main']", "#content", "body"):
        el = page.query_selector(selector)
        if el:
            raw = el.inner_text() or ""
            text = _clean_text(raw)
            if len(text) > 200:
                break
    return PageContent(url=url, title=title, text=text)


def navigate(url: str) -> dict:
    """Navigate to URL, return {title, url}."""
    page = _get_page()
    page.goto(url, timeout=30000, wait_until="domcontentloaded")
    return {"title": page.title(), "url": page.url}


def click_element(selector: str) -> dict:
    """Click an element on the current page."""
    page = _get_page()
    try:
        page.click(selector, timeout=5000)
        return {"success": True, "selector": selector}
    except Exception as e:
        return {"success": False, "error": str(e)}


def type_text(text: str) -> dict:
    """Type text on the current page."""
    page = _get_page()
    try:
        page.keyboard.type(text)
        return {"success": True}
    except Exception as e:
        return {"success": False, "error": str(e)}


def take_screenshot() -> bytes:
    """Capture current page as PNG bytes."""
    page = _get_page()
    return page.screenshot(full_page=False)


def screenshot(url: str, path: Optional[str] = None) -> str:
    """Navigate to URL, take full-page screenshot, return path."""
    page = _get_page()
    page.goto(url, timeout=30000)
    out_path = path or "/tmp/jarvis_screenshot.png"
    page.screenshot(path=out_path, full_page=True)
    return out_path


def research(topic: str) -> ResearchResult:
    """Search for topic, visit top 3 results, compile summary."""
    results = search(topic)
    sources: list[PageContent] = []
    for r in results[:3]:
        try:
            content = visit(r.url)
            sources.append(content)
        except Exception:
            continue
    parts = [f"From {s.title}:\n{s.text[:1500]}" for s in sources]
    summary = "\n\n---\n\n".join(parts) if parts else f"No content found for: {topic}"
    return ResearchResult(topic=topic, sources=sources, summary=_clean_text(summary))


def close() -> None:
    """Shut down Playwright browser and clean up."""
    global _pw, _browser, _page
    try:
        if _browser:
            _browser.close()
        if _pw:
            _pw.stop()
    except Exception:
        pass
    _pw = None
    _browser = None
    _page = None
