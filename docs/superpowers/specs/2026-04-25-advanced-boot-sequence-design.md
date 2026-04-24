# Advanced Boot Sequence — Design Spec
**Date:** 2026-04-25  
**Status:** Approved

---

## Overview

Replace the current single-shot `_send_briefing()` with a cinematic multi-step boot sequence. JARVIS runs 5 system checks in parallel, streams live progress to the briefing card (spinner → checkmark per system), then speaks one condensed summary once all checks complete.

---

## Architecture

Two phases on every WebSocket connect:

1. **Scan phase** — 5 async tasks run concurrently, each emitting a `boot_progress` WebSocket message the moment it resolves
2. **Speak phase** — once all tasks settle, backend emits `boot_complete` and speaks a single polished briefing

The briefing card is always shown immediately on connect (with 5 pending rows), so the user sees JARVIS working from the first frame.

---

## Backend Changes (`server.py`)

### New WebSocket message types

```json
// Sent as each system resolves
{"type": "boot_progress", "system": "weather|market|calendar|email|system", "status": "ok|error", "detail": "string shown on card"}

// Sent once all 5 are done
{"type": "boot_complete", "speech": "full greeting string"}
```

### `_send_briefing()` rewrite

Replace current implementation with:

```python
async def _send_briefing(ws, speak=True):
    # 1. Send initial card with 5 pending rows
    await ws.send_json({"type": "boot_start", "systems": ["weather","market","calendar","email","system"]})

    # 2. Run all 5 checks concurrently
    results = await asyncio.gather(
        _check_weather(ws),
        _check_market(ws),
        _check_calendar(ws),
        _check_email(ws),
        _check_system(ws),
        return_exceptions=True,
    )

    # 3. Speak summary if requested
    if speak:
        speech = _build_speech(results)
        await ws.send_json({"type": "boot_complete", "speech": speech})
        await speak_chunked(ws, speech)
        await ws.send_json({"type": "status", "state": "idle"})
```

### Five check functions

Each follows this pattern — resolve within 5s or emit error:

| Function | Data source | Detail string example |
|---|---|---|
| `_check_weather(ws)` | `context_cache.weather` (already cached) | `"Partly cloudy, 24°C — Pune"` |
| `_check_market(ws)` | Yahoo Finance via `market.py` | `"Nifty ▲0.4% · BTC ▼1.2%"` |
| `_check_calendar(ws)` | Apple Calendar via `calendar_access.py` | `"3 meetings, first at 10:00 AM"` |
| `_check_email(ws)` | Apple Mail via `mail_access.py` | `"7 unread"` |
| `_check_system(ws)` | Ping Anthropic API + check Groq key set | `"All APIs online"` |

Each emits immediately on resolve:
```python
await ws.send_json({"type": "boot_progress", "system": "calendar", "status": "ok", "detail": "3 meetings, first at 10:00 AM"})
```

On timeout or exception:
```python
await ws.send_json({"type": "boot_progress", "system": "email", "status": "error", "detail": "unavailable"})
```

Timeout per check: **5 seconds** (via `asyncio.wait_for`).

### Speech builder `_build_speech(results)`

Assembles one sentence per available system, skips errored ones:

> "All systems ready. Good morning, sir. Partly cloudy, 24°C in Pune. Markets: Nifty up 0.4%, BTC down 1.2%. You have 3 meetings today, first at 10am. 7 unread emails. No critical tasks pending."

If >2 systems failed: opens with "Most systems online, sir." instead of "All systems ready."

---

## Frontend Changes

### `briefing.ts` — new message handlers

**`boot_start`** — render card immediately with 5 rows, each showing spinner:
```
⟳  Weather
⟳  Markets  
⟳  Calendar
⟳  Email
⟳  System
```

**`boot_progress`** — flip matching row:
- `status: "ok"` → `✓  <detail>`  (cyan)
- `status: "error"` → `⚠  unavailable`  (muted red)

**`boot_complete`** — no card change needed; backend speaks the summary.

### `main.ts` — wire new message types

```ts
} else if (msg.type === "boot_start") {
    showBootCard(msg.systems as string[]);
} else if (msg.type === "boot_progress") {
    updateBootRow(msg.system as string, msg.status as string, msg.detail as string);
}
```

`showBriefingCard` (existing market/weather card) is still used for manual "morning briefing" voice commands — boot sequence uses a separate render path within the same `#briefing-card` element.

### `style.css` — boot row styles

```css
.boot-row { display: flex; align-items: center; gap: 8px; font-size: 11px; padding: 3px 0; }
.boot-row .boot-icon { width: 14px; text-align: center; }
.boot-row .boot-icon.pending { color: rgba(14,165,233,0.4); animation: spin 1s linear infinite; }
.boot-row .boot-icon.ok { color: rgba(34,197,94,0.9); }
.boot-row .boot-icon.error { color: rgba(239,68,68,0.6); }
.boot-row .boot-detail { color: rgba(255,255,255,0.5); }

@keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
```

---

## Speak gate

Same logic as current: voice greeting only fires if >60s since last connection. Card always shows.

---

## Error Handling

- Each check wrapped in `asyncio.wait_for(..., timeout=5.0)` — never blocks boot
- `return_exceptions=True` in `gather` — one failure doesn't abort others
- Failed systems show `⚠ unavailable` on card, omitted from speech
- If Anthropic ping fails, system check shows error but JARVIS still boots normally

---

## Files Changed

| File | Change |
|---|---|
| `server.py` | Rewrite `_send_briefing()`, add 5 `_check_*` functions + `_build_speech()`, add `boot_start`/`boot_progress`/`boot_complete` message types |
| `frontend/src/briefing.ts` | Add `showBootCard()`, `updateBootRow()`, handle new message types |
| `frontend/src/main.ts` | Wire `boot_start` and `boot_progress` to new briefing functions |
| `frontend/src/style.css` | Add `.boot-row`, `.boot-icon`, `@keyframes spin` |
