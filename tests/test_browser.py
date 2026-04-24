import pytest
from unittest.mock import MagicMock, patch


# ── Pure utility ──────────────────────────────────────────────────────────────

def test_clean_text_collapses_newlines():
    from browser import _clean_text
    raw = "line one\n\n\n\nline two\n\n\nline three"
    result = _clean_text(raw)
    assert "line one" in result
    assert "line two" in result
    assert "\n\n\n" not in result


def test_clean_text_truncates_at_5000():
    from browser import _clean_text
    long = "x" * 6000
    assert len(_clean_text(long)) == 5000


def test_clean_text_empty():
    from browser import _clean_text
    assert _clean_text("") == ""


def test_search_result_dataclass():
    from browser import SearchResult
    r = SearchResult(title="Test", url="https://example.com", snippet="A snippet")
    assert r.title == "Test"
    assert r.url == "https://example.com"
    assert r.snippet == "A snippet"


def test_page_content_dataclass():
    from browser import PageContent
    p = PageContent(url="https://example.com", title="Example", text="Hello world")
    assert p.text == "Hello world"


def test_research_result_dataclass():
    from browser import ResearchResult, PageContent
    src = PageContent(url="https://example.com", title="Ex", text="content")
    r = ResearchResult(topic="AI trends", sources=[src], summary="Summary text")
    assert r.topic == "AI trends"
    assert len(r.sources) == 1


def test_close_with_no_browser_started():
    """close() with nothing started must not raise."""
    import browser
    browser._pw = None
    browser._browser = None
    browser._page = None
    browser.close()  # must not raise


def test_search_calls_page_goto(monkeypatch):
    from browser import SearchResult
    mock_page = MagicMock()
    mock_el = MagicMock()
    mock_title = MagicMock()
    mock_title.inner_text.return_value = "Test Result"
    mock_url_el = MagicMock()
    mock_url_el.inner_text.return_value = "example.com"
    mock_snippet = MagicMock()
    mock_snippet.inner_text.return_value = "A snippet about something"
    mock_el.query_selector.side_effect = lambda sel: {
        ".result__a": mock_title,
        ".result__url": mock_url_el,
        ".result__snippet": mock_snippet,
    }.get(sel)
    mock_page.query_selector_all.return_value = [mock_el]

    import browser
    monkeypatch.setattr(browser, "_get_page", lambda: mock_page)

    results = browser.search("test query")
    mock_page.goto.assert_called_once()
    assert len(results) == 1
    assert results[0].title == "Test Result"


def test_visit_returns_page_content(monkeypatch):
    mock_page = MagicMock()
    mock_page.title.return_value = "Example Page"
    mock_page.url = "https://example.com"
    mock_el = MagicMock()
    mock_el.inner_text.return_value = "This is the main content of the page."
    mock_page.query_selector.side_effect = lambda sel: mock_el if sel == "main" else None

    import browser
    monkeypatch.setattr(browser, "_get_page", lambda: mock_page)

    result = browser.visit("https://example.com")
    assert result.title == "Example Page"
    assert "main content" in result.text


def test_research_combines_sources(monkeypatch):
    import browser
    from browser import SearchResult, PageContent

    monkeypatch.setattr(browser, "search", lambda q: [
        SearchResult(title="Article 1", url="https://a.com", snippet=""),
        SearchResult(title="Article 2", url="https://b.com", snippet=""),
    ])
    monkeypatch.setattr(browser, "visit", lambda url: PageContent(
        url=url, title=f"Title for {url}", text=f"Content from {url}"
    ))

    result = browser.research("machine learning")
    assert result.topic == "machine learning"
    assert len(result.sources) == 2
    assert "https://a.com" in result.summary or "Content from" in result.summary
