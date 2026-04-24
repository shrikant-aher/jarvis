"""Market data + AI news fetcher — Yahoo Finance (free, no auth) + Hacker News."""
import asyncio
import httpx

_TICKERS = {
    "Nifty 50": "^NSEI",
    "S&P 500": "^GSPC",
    "NASDAQ": "^IXIC",
    "BTC": "BTC-USD",
}

_HN_AI_KEYWORDS = {
    "ai", "gpt", "llm", "openai", "anthropic", "gemini", "claude",
    "machine learning", "deep learning", "neural", "mistral", "llama",
    "model", "artificial intelligence", "copilot", "diffusion",
}


async def get_market_snapshot() -> list[dict]:
    """Return list of {name, price, change_pct} for each ticker. Empty on failure."""
    results = []
    async with httpx.AsyncClient(timeout=8) as client:
        tasks = [_fetch_ticker(client, name, sym) for name, sym in _TICKERS.items()]
        raw = await asyncio.gather(*tasks, return_exceptions=True)
    for item in raw:
        if isinstance(item, dict):
            results.append(item)
    return results


async def _fetch_ticker(client: httpx.AsyncClient, name: str, symbol: str) -> dict:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
    params = {"interval": "1d", "range": "1d"}
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        resp = await client.get(url, params=params, headers=headers)
        data = resp.json()
        meta = data["chart"]["result"][0]["meta"]
        price = meta.get("regularMarketPrice", 0)
        prev = meta.get("previousClose") or meta.get("chartPreviousClose") or price
        change_pct = ((price - prev) / prev * 100) if prev else 0
        return {"name": name, "price": price, "change_pct": round(change_pct, 2)}
    except Exception:
        return {}


async def get_ai_news(count: int = 3) -> list[str]:
    """Return up to `count` AI-related headlines from HN top stories."""
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            r = await client.get("https://hacker-news.firebaseio.com/v0/topstories.json")
            ids = r.json()[:30]
            tasks = [_fetch_hn_item(client, sid) for sid in ids]
            items = await asyncio.gather(*tasks, return_exceptions=True)
        headlines = []
        for item in items:
            if not isinstance(item, dict):
                continue
            title = item.get("title", "")
            if any(kw in title.lower() for kw in _HN_AI_KEYWORDS):
                headlines.append(title)
            if len(headlines) >= count:
                break
        return headlines
    except Exception:
        return []


async def _fetch_hn_item(client: httpx.AsyncClient, item_id: int) -> dict:
    try:
        r = await client.get(f"https://hacker-news.firebaseio.com/v0/item/{item_id}.json")
        return r.json() or {}
    except Exception:
        return {}


def format_market_for_voice(tickers: list[dict]) -> str:
    if not tickers:
        return "Markets data unavailable, sir."
    parts = []
    for t in tickers:
        sign = "up" if t["change_pct"] >= 0 else "down"
        parts.append(f"{t['name']} {sign} {abs(t['change_pct'])}%")
    return "Markets: " + ", ".join(parts) + "."


def format_market_for_card(tickers: list[dict]) -> list[dict]:
    """Return list of {name, change_pct, arrow} for the briefing card."""
    out = []
    for t in tickers:
        out.append({
            "name": t["name"],
            "change_pct": t["change_pct"],
            "arrow": "▲" if t["change_pct"] >= 0 else "▼",
            "positive": t["change_pct"] >= 0,
        })
    return out
