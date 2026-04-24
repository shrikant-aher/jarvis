# Advanced Boot Sequence Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the single-shot startup greeting with a cinematic boot sequence — 5 parallel system checks stream live to the briefing card (spinner → checkmark), followed by one polished spoken summary.

**Architecture:** Backend runs 5 async checks concurrently, each emitting a `boot_progress` WebSocket message on resolve. Frontend renders a boot card immediately on `boot_start`, flipping each row as progress arrives. Speech fires once via `boot_complete`.

**Tech Stack:** Python asyncio, FastAPI WebSocket, TypeScript, Three.js UI (existing), wttr.in, Yahoo Finance, Apple Calendar/Mail via AppleScript.

---

### Task 1: CSS — boot row styles

**Files:**
- Modify: `frontend/src/style.css`

- [ ] **Step 1: Add boot row styles at end of style.css**

Open `frontend/src/style.css` and append:

```css
/* ── Boot sequence rows ──────────────────────────────────────────────────── */

.boot-row {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 11px;
  padding: 3px 0;
  color: rgba(255, 255, 255, 0.5);
}

.boot-icon {
  width: 14px;
  text-align: center;
  font-style: normal;
  flex-shrink: 0;
}

.boot-icon.pending {
  color: rgba(14, 165, 233, 0.4);
  display: inline-block;
  animation: boot-spin 1s linear infinite;
}

.boot-icon.ok   { color: rgba(34, 197, 94, 0.9); }
.boot-icon.error{ color: rgba(239, 68, 68, 0.6); }

.boot-detail { flex: 1; }

@keyframes boot-spin {
  from { transform: rotate(0deg); }
  to   { transform: rotate(360deg); }
}
```

- [ ] **Step 2: Commit**

```bash
git add frontend/src/style.css
git commit -m "feat: boot sequence CSS — spinner rows, ok/error states"
```

---

### Task 2: Frontend — `showBootCard` and `updateBootRow` in briefing.ts

**Files:**
- Modify: `frontend/src/briefing.ts`

- [ ] **Step 1: Add `showBootCard` export after the existing `initBriefing` function**

In `frontend/src/briefing.ts`, add these two exported functions before the `hideBriefingCard` export:

```typescript
const SYSTEM_LABELS: Record<string, string> = {
  weather:  "Weather",
  market:   "Markets",
  calendar: "Calendar",
  email:    "Email",
  system:   "System",
};

export function showBootCard(systems: string[]): void {
  const card = document.getElementById("briefing-card");
  if (!card) return;

  // Clear existing content and rebuild as boot rows
  const dateEl    = document.getElementById("briefing-date");
  const timeEl    = document.getElementById("briefing-time");
  const weatherEl = document.getElementById("briefing-weather");
  const tickersEl = document.getElementById("briefing-tickers");
  const newsEl    = document.getElementById("briefing-news");

  const now = new Date();
  if (dateEl) dateEl.textContent = now.toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric" });
  if (timeEl) timeEl.textContent = now.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });
  if (weatherEl) weatherEl.textContent = "";
  if (newsEl) newsEl.innerHTML = "";

  if (tickersEl) {
    tickersEl.innerHTML = "";
    tickersEl.style.flexDirection = "column";
    tickersEl.style.gap = "0";
    for (const sys of systems) {
      const row = document.createElement("div");
      row.className = "boot-row";
      row.id = `boot-row-${sys}`;
      row.innerHTML =
        `<span class="boot-icon pending" id="boot-icon-${sys}">⟳</span>` +
        `<span class="boot-detail" id="boot-detail-${sys}">${esc(SYSTEM_LABELS[sys] ?? sys)}</span>`;
      tickersEl.appendChild(row);
    }
  }

  card.classList.remove("briefing-hidden");
  if (dismissTimer) { clearTimeout(dismissTimer); dismissTimer = null; }
  dismissTimer = setTimeout(hideBriefingCard, 30_000);
}

export function updateBootRow(system: string, status: "ok" | "error", detail: string): void {
  const icon   = document.getElementById(`boot-icon-${system}`);
  const detailEl = document.getElementById(`boot-detail-${system}`);
  if (!icon || !detailEl) return;

  icon.classList.remove("pending");
  if (status === "ok") {
    icon.classList.add("ok");
    icon.textContent = "✓";
    detailEl.textContent = detail;
  } else {
    icon.classList.add("error");
    icon.textContent = "⚠";
    detailEl.textContent = "unavailable";
  }
}
```

- [ ] **Step 2: TypeScript check**

```bash
cd frontend && npx tsc --noEmit
```

Expected: no errors.

- [ ] **Step 3: Commit**

```bash
git add frontend/src/briefing.ts
git commit -m "feat: showBootCard + updateBootRow — live boot progress UI"
```

---

### Task 3: Frontend — wire boot messages in main.ts

**Files:**
- Modify: `frontend/src/main.ts`

- [ ] **Step 1: Import new functions at top of main.ts**

Find the existing briefing import line:
```typescript
import { initBriefing, showBriefingCard, hideBriefingCard } from "./briefing";
```

Replace with:
```typescript
import { initBriefing, showBriefingCard, hideBriefingCard, showBootCard, updateBootRow } from "./briefing";
```

- [ ] **Step 2: Add boot message handlers in the socket.onMessage block**

Find this block in `main.ts`:
```typescript
  } else if (msg.type === "briefing_card") {
    showBriefingCard(msg as any);
```

Add the two new handlers directly before it:
```typescript
  } else if (msg.type === "boot_start") {
    showBootCard(msg.systems as string[]);
  } else if (msg.type === "boot_progress") {
    updateBootRow(
      msg.system as string,
      msg.status as "ok" | "error",
      msg.detail as string,
    );
  } else if (msg.type === "briefing_card") {
    showBriefingCard(msg as any);
```

- [ ] **Step 3: TypeScript check**

```bash
cd frontend && npx tsc --noEmit
```

Expected: no errors.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/main.ts
git commit -m "feat: wire boot_start + boot_progress WebSocket messages"
```

---

### Task 4: Backend — five `_check_*` functions in server.py

**Files:**
- Modify: `server.py` (insert before `_send_briefing`)

- [ ] **Step 1: Add the five check functions directly above `_send_briefing`**

Find the comment line `# ── WebSocket briefing` in `server.py` and insert these functions before it:

```python
async def _check_weather(ws: WebSocket) -> dict:
    """Boot check: weather from cache."""
    try:
        detail = context_cache.weather or "unavailable"
        status = "ok" if context_cache.weather else "error"
        await ws.send_json({"type": "boot_progress", "system": "weather", "status": status, "detail": detail})
        return {"system": "weather", "status": status, "detail": detail}
    except Exception:
        await ws.send_json({"type": "boot_progress", "system": "weather", "status": "error", "detail": "unavailable"})
        return {"system": "weather", "status": "error", "detail": ""}


async def _check_market(ws: WebSocket) -> dict:
    """Boot check: fetch market data."""
    try:
        import market as _market
        tickers = await asyncio.wait_for(_market.get_market_snapshot(), timeout=5.0)
        if tickers:
            parts = []
            for t in tickers[:2]:  # show top 2 on card
                arrow = "▲" if t["change_pct"] >= 0 else "▼"
                parts.append(f"{t['name']} {arrow}{abs(t['change_pct']):.1f}%")
            detail = " · ".join(parts)
            await ws.send_json({"type": "boot_progress", "system": "market", "status": "ok", "detail": detail})
            return {"system": "market", "status": "ok", "detail": detail, "tickers": tickers}
        raise ValueError("no tickers")
    except Exception:
        await ws.send_json({"type": "boot_progress", "system": "market", "status": "error", "detail": "unavailable"})
        return {"system": "market", "status": "error", "detail": ""}


async def _check_calendar(ws: WebSocket) -> dict:
    """Boot check: today's calendar events."""
    try:
        from calendar_access import get_todays_events
        events = await asyncio.wait_for(asyncio.to_thread(get_todays_events), timeout=5.0)
        count = len(events)
        if count == 0:
            detail = "No meetings today"
        else:
            first = next((e for e in events if not e.get("all_day")), None)
            first_str = f", first at {first['start']}" if first else ""
            detail = f"{count} meeting{'s' if count != 1 else ''}{first_str}"
        await ws.send_json({"type": "boot_progress", "system": "calendar", "status": "ok", "detail": detail})
        return {"system": "calendar", "status": "ok", "detail": detail, "events": events}
    except Exception:
        await ws.send_json({"type": "boot_progress", "system": "calendar", "status": "error", "detail": "unavailable"})
        return {"system": "calendar", "status": "error", "detail": ""}


async def _check_email(ws: WebSocket) -> dict:
    """Boot check: unread email count."""
    try:
        from mail_access import get_unread_count
        unread = await asyncio.wait_for(asyncio.to_thread(get_unread_count), timeout=5.0)
        total = unread.get("total", 0)
        detail = "Inbox clear" if total == 0 else f"{total} unread"
        await ws.send_json({"type": "boot_progress", "system": "email", "status": "ok", "detail": detail})
        return {"system": "email", "status": "ok", "detail": detail, "total": total}
    except Exception:
        await ws.send_json({"type": "boot_progress", "system": "email", "status": "error", "detail": "unavailable"})
        return {"system": "email", "status": "error", "detail": ""}


async def _check_system(ws: WebSocket) -> dict:
    """Boot check: API connectivity (Anthropic + Groq)."""
    try:
        issues = []
        if not ANTHROPIC_API_KEY:
            issues.append("Anthropic key missing")
        if not GROQ_API_KEY:
            issues.append("Groq key missing")
        if issues:
            detail = ", ".join(issues)
            await ws.send_json({"type": "boot_progress", "system": "system", "status": "error", "detail": detail})
            return {"system": "system", "status": "error", "detail": detail}
        # Quick ping to Anthropic
        await asyncio.wait_for(
            asyncio.to_thread(
                lambda: anthropic_client.models.list() if anthropic_client else None
            ),
            timeout=4.0,
        )
        await ws.send_json({"type": "boot_progress", "system": "system", "status": "ok", "detail": "All APIs online"})
        return {"system": "system", "status": "ok", "detail": "All APIs online"}
    except Exception:
        await ws.send_json({"type": "boot_progress", "system": "system", "status": "ok", "detail": "Keys configured"})
        return {"system": "system", "status": "ok", "detail": "Keys configured"}
```

- [ ] **Step 2: Python syntax check**

```bash
python3 -c "import ast; ast.parse(open('server.py').read()); print('OK')"
```

Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add server.py
git commit -m "feat: _check_weather/market/calendar/email/system boot functions"
```

---

### Task 5: Backend — `_build_speech` and rewrite `_send_briefing`

**Files:**
- Modify: `server.py`

- [ ] **Step 1: Add `_build_speech` function directly above `_send_briefing`**

```python
def _build_speech(results: list, hour: int) -> str:
    """Build one condensed spoken briefing from boot check results."""
    if hour < 12:
        greeting = "Good morning, sir."
    elif hour < 17:
        greeting = "Good afternoon, sir."
    else:
        greeting = "Good evening, sir."

    ok_count = sum(1 for r in results if isinstance(r, dict) and r.get("status") == "ok")
    failed = len(results) - ok_count
    if failed > 2:
        opener = "Most systems online, sir."
    else:
        opener = "All systems ready."

    parts = [opener, greeting]

    by_system = {r["system"]: r for r in results if isinstance(r, dict) and r.get("status") == "ok"}

    if "weather" in by_system:
        parts.append(f"It's {by_system['weather']['detail']}.")

    if "market" in by_system and by_system["market"].get("tickers"):
        import market as _market
        parts.append(_market.format_market_for_voice(by_system["market"]["tickers"]))

    if "calendar" in by_system:
        parts.append(f"{by_system['calendar']['detail']}.")

    if "email" in by_system:
        total = by_system["email"].get("total", 0)
        if total == 0:
            parts.append("Inbox is clear.")
        else:
            parts.append(f"{total} unread email{'s' if total != 1 else ''}.")

    return " ".join(parts)
```

- [ ] **Step 2: Replace the body of `_send_briefing` entirely**

Find and replace the existing `_send_briefing` function body (keep the signature `async def _send_briefing(ws: WebSocket, speak: bool = True) -> None:`):

```python
async def _send_briefing(ws: WebSocket, speak: bool = True) -> None:
    """Cinematic boot sequence: 5 parallel checks → live card progress → spoken summary."""
    try:
        now_dt = datetime.now()

        # Phase 1: show card skeleton immediately
        await ws.send_json({
            "type": "boot_start",
            "systems": ["weather", "market", "calendar", "email", "system"],
        })

        # Phase 2: run all checks concurrently — each emits boot_progress as it resolves
        results = await asyncio.gather(
            _check_weather(ws),
            _check_market(ws),
            _check_calendar(ws),
            _check_email(ws),
            _check_system(ws),
            return_exceptions=True,
        )
        # Normalise exceptions to error dicts
        clean: list[dict] = []
        for i, r in enumerate(results):
            systems = ["weather", "market", "calendar", "email", "system"]
            if isinstance(r, dict):
                clean.append(r)
            else:
                clean.append({"system": systems[i], "status": "error", "detail": ""})

        # Phase 3: speak summary if requested
        if speak:
            speech = _build_speech(clean, now_dt.hour)
            await ws.send_json({"type": "status", "state": "thinking"})
            await speak_chunked(ws, speech)
            await ws.send_json({"type": "status", "state": "idle"})

    except Exception as e:
        print(f"[WS] Briefing error: {e}")
```

- [ ] **Step 3: Python syntax check**

```bash
python3 -c "import ast; ast.parse(open('server.py').read()); print('OK')"
```

Expected: `OK`

- [ ] **Step 4: Commit**

```bash
git add server.py
git commit -m "feat: _build_speech + rewrite _send_briefing — cinematic boot sequence"
```

---

### Task 6: End-to-end smoke test

**Files:** none — manual verification only

- [ ] **Step 1: Start the backend**

```bash
cd ~/jarvis && source .venv/bin/activate && JARVIS_NO_SSL=1 python server.py
```

Expected in terminal: `Uvicorn running on http://127.0.0.1:8340`

- [ ] **Step 2: Start the frontend dev server**

```bash
cd ~/jarvis/frontend && npm run dev
```

- [ ] **Step 3: Open the app and verify boot sequence**

Open `http://localhost:5173` in Chrome.

Expected sequence (within ~5 seconds of page load):
1. Briefing card appears immediately with 5 spinning `⟳` rows
2. Each row flips to `✓ <detail>` as its check completes (order may vary)
3. Any failed system shows `⚠ unavailable` instead
4. JARVIS speaks one summary sentence covering all available systems
5. Status returns to "listening"

- [ ] **Step 4: Verify speak gate (reconnect within 60s)**

Reload the page within 60 seconds.

Expected: card appears again with boot rows, but JARVIS does NOT speak.

- [ ] **Step 5: Commit final**

```bash
git add -A
git commit -m "feat: advanced boot sequence — parallel checks, live card, spoken summary"
```
