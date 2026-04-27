# Welcome Home Cinematic Experience Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** When JARVIS is woken by double clap, deliver an Iron Man-style cinematic experience: orb collapses dark, boot sound plays, orb expands, "Welcome home, sir" is spoken, systems check in one by one each surging the orb.

**Architecture:** The wake listener POSTs to `/api/wake` after opening the app. The server sets a `_wake_pending` flag. The next WebSocket connection within 15s claims the flag and receives a `boot_welcome` message before `boot_start`, plus a "Welcome home" spoken greeting. The frontend plays a synthesized boot sound, collapses the orb, then expands it as systems resolve.

**Tech Stack:** Python/FastAPI (server), sounddevice/httpx (wake listener), TypeScript/Web Audio API/Three.js (frontend)

---

## File Structure

| File | Action | Change |
|---|---|---|
| `wake_listener.py` | Modify | Add `_post_wake_signal()` + call from `launch_jarvis()` |
| `server.py` | Modify | `_wake_pending` flag, `welcome` param on `_build_speech` + `_send_briefing`, update `/api/wake` + WS connect |
| `frontend/src/sound.ts` | Create | `playBootSound()` — Web Audio API synthesized tones |
| `frontend/src/orb.ts` | Modify | Add `setWaking()`, `setExpanding()`, `surge()` to `Orb` interface + impl |
| `frontend/src/main.ts` | Modify | Handle `boot_welcome`, call `playBootSound()` + orb methods, `surge()` on boot_progress OK |
| `tests/test_wake_listener.py` | Modify | Add `test_post_wake_signal_*` tests |
| `tests/test_server_utils.py` | Modify | Add `test_build_speech_*` tests |

---

### Task 1: wake_listener.py — POST wake signal after launch (TDD)

**Files:**
- Modify: `wake_listener.py` — add `_post_wake_signal()`, update `launch_jarvis()`
- Modify: `tests/test_wake_listener.py` — add 2 tests

- [ ] **Step 1: Append failing tests to `tests/test_wake_listener.py`**

```python
def test_post_wake_signal_success():
    with patch("wake_listener.httpx.post") as mock_post, \
         patch("wake_listener.time.sleep"):
        mock_post.return_value = MagicMock(status_code=200)
        wake_listener._post_wake_signal()
        mock_post.assert_called_once()
        call_url = mock_post.call_args[0][0]
        assert "/api/wake" in call_url


def test_post_wake_signal_failure_is_logged(caplog):
    import logging
    with patch("wake_listener.httpx.post", side_effect=Exception("refused")), \
         patch("wake_listener.time.sleep"):
        with caplog.at_level(logging.WARNING, logger="root"):
            wake_listener._post_wake_signal()
        assert any("wake signal" in r.message.lower() for r in caplog.records)
```

- [ ] **Step 2: Run to confirm failure**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && pytest tests/test_wake_listener.py::test_post_wake_signal_success -v
```

Expected: `AttributeError: module 'wake_listener' has no attribute '_post_wake_signal'`

- [ ] **Step 3: Add `_post_wake_signal` to `wake_listener.py` and update `launch_jarvis`**

In `wake_listener.py`, after the `open_app()` function and before `launch_jarvis()`, add:

```python
def _post_wake_signal() -> None:
    """POST /api/wake after a 2s delay so the frontend has time to load."""
    time.sleep(2)
    try:
        headers: dict[str, str] = {}
        wake_key = os.getenv("JARVIS_WAKE_KEY", "")
        if wake_key:
            headers["X-Jarvis-Wake-Key"] = wake_key
        httpx.post(f"{SERVER_URL}/api/wake", headers=headers, timeout=3.0, verify=False)
        logging.info("Wake signal sent to server")
    except Exception as exc:
        logging.warning(f"Could not send wake signal: {exc}")
```

Then update `launch_jarvis()` to:

```python
def launch_jarvis() -> None:
    logging.info("Launching JARVIS...")
    if not is_server_running():
        start_server()
    open_app()
    threading.Thread(target=_post_wake_signal, daemon=True).start()
```

- [ ] **Step 4: Run all wake_listener tests**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && pytest tests/test_wake_listener.py -v
```

Expected: 22 tests PASSED.

- [ ] **Step 5: Commit**

```bash
git add wake_listener.py tests/test_wake_listener.py
git commit -m "feat: wake_listener posts /api/wake after launching app"
```

---

### Task 2: server.py — _build_speech welcome param (TDD)

**Files:**
- Modify: `server.py` — add `welcome` param to `_build_speech`
- Modify: `tests/test_server_utils.py` — add 3 tests

- [ ] **Step 1: Read the existing `_build_speech` signature**

```bash
grep -n "def _build_speech" /Users/shrikant.aher/jarvis/server.py
```

Note the line number — you'll need it for Step 3.

- [ ] **Step 2: Write failing tests in `tests/test_server_utils.py`**

Append to the file (or create if it doesn't have these tests):

```python
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

# Import only _build_speech — avoid full server startup
from server import _build_speech


def _ok(system: str, detail: str = "test") -> dict:
    return {"system": system, "status": "ok", "detail": detail}


def test_build_speech_welcome_opener():
    results = [_ok("weather", "22°C"), _ok("calendar", "No events"), _ok("email"), _ok("market"), _ok("system")]
    speech = _build_speech(results, hour=9, welcome=True)
    assert speech.startswith("Welcome home, sir.")
    assert "Good morning" not in speech


def test_build_speech_normal_morning():
    results = [_ok("weather", "22°C"), _ok("calendar", "No events"), _ok("email"), _ok("market"), _ok("system")]
    speech = _build_speech(results, hour=9, welcome=False)
    assert "Good morning, sir." in speech
    assert "Welcome home" not in speech


def test_build_speech_welcome_includes_weather():
    results = [_ok("weather", "partly cloudy, 18°C"), _ok("calendar", "2 events"), _ok("email"), _ok("market"), _ok("system")]
    speech = _build_speech(results, hour=14, welcome=True)
    assert "18°C" in speech or "partly cloudy" in speech
```

- [ ] **Step 3: Run to confirm failure**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && pytest tests/test_server_utils.py::test_build_speech_welcome_opener -v
```

Expected: `TypeError: _build_speech() got an unexpected keyword argument 'welcome'`

- [ ] **Step 4: Update `_build_speech` in `server.py`**

Find the function (around line 1450) and change the signature and opener logic:

```python
def _build_speech(results: list, hour: int, welcome: bool = False) -> str:
    """Build one condensed spoken briefing from boot check results."""
    if welcome:
        parts = ["Welcome home, sir."]
    else:
        if hour < 12:
            greeting = "Good morning, sir."
        elif hour < 17:
            greeting = "Good afternoon, sir."
        else:
            greeting = "Good evening, sir."

        ok_count = sum(1 for r in results if isinstance(r, dict) and r.get("status") == "ok")
        failed = len(results) - ok_count
        opener = "Most systems online, sir." if failed > 2 else "All systems ready."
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

- [ ] **Step 5: Run tests**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && pytest tests/test_server_utils.py -v
```

Expected: 3 new tests PASSED (plus any existing tests in the file).

- [ ] **Step 6: Commit**

```bash
git add server.py tests/test_server_utils.py
git commit -m "feat: _build_speech welcome param — 'Welcome home, sir.' opener"
```

---

### Task 3: server.py — _wake_pending flag + _send_briefing welcome mode

**Files:**
- Modify: `server.py` — `_wake_pending` vars, update `/api/wake`, update WS connect, update `_send_briefing`
- Modify: `tests/test_server_rest.py` — add wake flag test

- [ ] **Step 1: Append a failing test to `tests/test_server_rest.py`**

```python
def test_api_wake_sets_pending_flag(monkeypatch):
    import server
    # Reset flag before test
    server._wake_pending = False
    server._wake_pending_ts = 0.0
    monkeypatch.setattr(server, "JARVIS_WAKE_KEY", "")
    from fastapi.testclient import TestClient
    client = TestClient(server.app)
    resp = client.post("/api/wake")
    assert resp.status_code == 200
    # When no active websockets, flag should be set
    if not server._active_websockets:
        assert server._wake_pending is True
```

- [ ] **Step 2: Run to confirm failure**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && pytest tests/test_server_rest.py::test_api_wake_sets_pending_flag -v
```

Expected: `AttributeError: module 'server' has no attribute '_wake_pending'`

- [ ] **Step 3: Add `_wake_pending` vars near `_last_connection_time` in `server.py`**

Find the line with `_last_connection_time: float = 0.0` (around line 1234) and add after it:

```python
_wake_pending: bool = False
_wake_pending_ts: float = 0.0
```

- [ ] **Step 4: Update `/api/wake` endpoint in `server.py`**

Find `async def api_wake` and replace the entire function body:

```python
@app.post("/api/wake")
async def api_wake(request: Request):
    """Trigger a cinematic wake briefing. Sets _wake_pending for next WS connect (within 15s)."""
    global _wake_pending, _wake_pending_ts
    if JARVIS_WAKE_KEY:
        provided = request.headers.get("X-Jarvis-Wake-Key", "")
        if provided != JARVIS_WAKE_KEY:
            from fastapi import HTTPException
            raise HTTPException(status_code=401, detail="Invalid wake key")
    _wake_pending = True
    _wake_pending_ts = time.time()
    live = list(_active_websockets)
    for ws in live:
        _fire_and_forget(_send_briefing(ws, welcome=True))
    if live:
        _wake_pending = False  # consumed by active connections
    return {"status": "ok", "clients": len(live)}
```

- [ ] **Step 5: Update WebSocket connect handler in `server.py`**

Find the block near line 1534 that reads:

```python
    now = time.time()
    speak_greeting = now - _last_connection_time > 60
    _fire_and_forget(_send_briefing(websocket, speak=speak_greeting))
    _last_connection_time = now
```

Replace with:

```python
    global _last_connection_time, _wake_pending, _wake_pending_ts
    now = time.time()
    speak_greeting = now - _last_connection_time > 60
    welcome = False
    if _wake_pending and (now - _wake_pending_ts) < 15:
        _wake_pending = False
        welcome = True
        speak_greeting = True
    _fire_and_forget(_send_briefing(websocket, speak=speak_greeting, welcome=welcome))
    _last_connection_time = now
```

- [ ] **Step 6: Update `_send_briefing` signature and add `boot_welcome` send**

Find `async def _send_briefing(ws: WebSocket, speak: bool = True) -> None:` and replace with:

```python
async def _send_briefing(ws: WebSocket, speak: bool = True, welcome: bool = False) -> None:
    """Cinematic boot sequence: optional welcome → 5 parallel checks → spoken summary."""
    try:
        now_dt = datetime.now()

        if welcome:
            await ws.send_json({"type": "boot_welcome"})
            await asyncio.sleep(0.5)

        # Phase 1: show card skeleton immediately
        await ws.send_json({
            "type": "boot_start",
            "systems": ["weather", "market", "calendar", "email", "system"],
        })

        # Phase 2: run all checks concurrently
        results = await asyncio.gather(
            _check_weather(ws),
            _check_market(ws),
            _check_calendar(ws),
            _check_email(ws),
            _check_system(ws),
            return_exceptions=True,
        )
        clean: list[dict] = []
        for i, r in enumerate(results):
            systems = ["weather", "market", "calendar", "email", "system"]
            if isinstance(r, dict):
                clean.append(r)
            else:
                clean.append({"system": systems[i], "status": "error", "detail": ""})

        # Phase 3: speak summary
        if speak:
            speech = _build_speech(clean, now_dt.hour, welcome=welcome)
            await ws.send_json({"type": "status", "state": "thinking"})
            await speak_chunked(ws, speech)
            await ws.send_json({"type": "status", "state": "idle"})

    except Exception as e:
        print(f"[WS] Briefing error: {e}")
```

- [ ] **Step 7: Run tests**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && pytest tests/test_server_rest.py tests/test_server_utils.py -v
```

Expected: all tests PASSED including the new wake flag test.

- [ ] **Step 8: Commit**

```bash
git add server.py tests/test_server_rest.py
git commit -m "feat: _wake_pending flag + _send_briefing welcome mode + boot_welcome message"
```

---

### Task 4: frontend/src/sound.ts — playBootSound()

**Files:**
- Create: `frontend/src/sound.ts`

No unit tests — Web Audio API is not available in Node test environments. Verified by TypeScript compile in Task 6.

- [ ] **Step 1: Create `frontend/src/sound.ts`**

```typescript
/**
 * Synthesized boot sound for the JARVIS welcome home sequence.
 * Uses Web Audio API — no external files needed.
 */
export function playBootSound(): void {
  let ctx: AudioContext;
  try {
    ctx = new AudioContext();
  } catch {
    return; // audio not available
  }

  const now = ctx.currentTime;

  // 1. Low hum: 80Hz sine, fade in then out
  const hum = ctx.createOscillator();
  const humGain = ctx.createGain();
  hum.type = "sine";
  hum.frequency.value = 80;
  humGain.gain.setValueAtTime(0, now);
  humGain.gain.linearRampToValueAtTime(0.25, now + 0.3);
  humGain.gain.linearRampToValueAtTime(0, now + 1.0);
  hum.connect(humGain);
  humGain.connect(ctx.destination);
  hum.start(now);
  hum.stop(now + 1.05);

  // 2. Rising sweep: 200Hz → 800Hz over 0.8s
  const sweep = ctx.createOscillator();
  const sweepGain = ctx.createGain();
  sweep.type = "sine";
  sweep.frequency.setValueAtTime(200, now + 0.1);
  sweep.frequency.linearRampToValueAtTime(800, now + 0.9);
  sweepGain.gain.setValueAtTime(0.15, now + 0.1);
  sweepGain.gain.linearRampToValueAtTime(0, now + 1.0);
  sweep.connect(sweepGain);
  sweepGain.connect(ctx.destination);
  sweep.start(now + 0.1);
  sweep.stop(now + 1.05);

  // 3. Three confirmation beeps: 1200Hz, 50ms each
  [0.9, 1.0, 1.1].forEach((offset) => {
    const beep = ctx.createOscillator();
    const beepGain = ctx.createGain();
    beep.type = "sine";
    beep.frequency.value = 1200;
    beepGain.gain.setValueAtTime(0.2, now + offset);
    beepGain.gain.linearRampToValueAtTime(0, now + offset + 0.05);
    beep.connect(beepGain);
    beepGain.connect(ctx.destination);
    beep.start(now + offset);
    beep.stop(now + offset + 0.06);
  });
}
```

- [ ] **Step 2: Verify the file exists**

```bash
ls /Users/shrikant.aher/jarvis/frontend/src/sound.ts
```

- [ ] **Step 3: Commit**

```bash
git add frontend/src/sound.ts
git commit -m "feat: synthesized boot sound via Web Audio API"
```

---

### Task 5: frontend/src/orb.ts — setWaking, setExpanding, surge

**Files:**
- Modify: `frontend/src/orb.ts` — extend `Orb` interface, add `expandingUntil` var, add 3 methods + faster lerp

- [ ] **Step 1: Extend the `Orb` interface**

Find this block in `orb.ts` (lines 5–8):

```typescript
export interface Orb {
  setState(state: OrbState): void;
  setAnalyser(analyser: AnalyserNode): void;
  dispose(): void;
}
```

Replace with:

```typescript
export interface Orb {
  setState(state: OrbState): void;
  setAnalyser(analyser: AnalyserNode): void;
  setWaking(): void;
  setExpanding(): void;
  surge(): void;
  dispose(): void;
}
```

- [ ] **Step 2: Add `expandingUntil` variable**

Find `let transitionEnergy = 0;` (around line 107) and add after it:

```typescript
  let expandingUntil = 0; // timestamp (ms) until fast-lerp expansion is active
```

- [ ] **Step 3: Update lerp section to use dynamic rate**

Find this block in the animate loop (around line 152):

```typescript
    const tgt = STATE_TARGETS[currentState];
    curRadius     += (tgt.radius     - curRadius)     * LERP_RATE;
    curSpeed      += (tgt.speed      - curSpeed)      * LERP_RATE;
    curBrightness += (tgt.brightness - curBrightness) * LERP_RATE;
    curSize       += (tgt.size       - curSize)       * LERP_RATE;
    curLines      += (tgt.lines      - curLines)      * LERP_RATE;
    curElectrons  += (tgt.electrons  - curElectrons)  * LERP_RATE;
```

Replace with:

```typescript
    const tgt = STATE_TARGETS[currentState];
    const lerpRate = expandingUntil > performance.now() ? 0.06 : LERP_RATE;
    curRadius     += (tgt.radius     - curRadius)     * lerpRate;
    curSpeed      += (tgt.speed      - curSpeed)      * lerpRate;
    curBrightness += (tgt.brightness - curBrightness) * lerpRate;
    curSize       += (tgt.size       - curSize)       * lerpRate;
    curLines      += (tgt.lines      - curLines)      * lerpRate;
    curElectrons  += (tgt.electrons  - curElectrons)  * lerpRate;
```

- [ ] **Step 4: Add three methods to the returned object**

Find the returned object (around line 309):

```typescript
  return {
    setState(state: OrbState) {
      if (state !== currentState) {
        transitionEnergy = 1.0;
        currentState = state;
      }
    },
    setAnalyser(a: AnalyserNode) {
      analyserNode = a;
    },
    dispose() {
      cancelAnimationFrame(animId);
      resizeObserver.disconnect();
      renderer.dispose();
    },
  };
```

Replace with:

```typescript
  return {
    setState(state: OrbState) {
      if (state !== currentState) {
        transitionEnergy = 1.0;
        currentState = state;
      }
    },
    setAnalyser(a: AnalyserNode) {
      analyserNode = a;
    },
    setWaking() {
      // Snap orb to collapsed dark state — instant, not lerped
      curRadius     = 3;
      curBrightness = 0.05;
      curSize       = 0.1;
      curLines      = 0;
      transitionEnergy = 0;
      // Zero all particle velocities so orb holds its collapsed shape
      for (let i = 0; i < velocities.length; i++) velocities[i] = 0;
    },
    setExpanding() {
      // Switch to listening state and use fast lerp for 1.5s
      currentState = "listening";
      transitionEnergy = 1.0;
      expandingUntil = performance.now() + 1500;
    },
    surge() {
      // Kick all particles outward — decays via existing drag (0.992/frame)
      const pos = (particleGeo.attributes["position"] as THREE.BufferAttribute).array as Float32Array;
      for (let i = 0; i < N_PARTICLES; i++) {
        const ix = i * 3, iy = ix + 1, iz = ix + 2;
        const dx = pos[ix], dy = pos[iy], dz = pos[iz];
        const dist = Math.sqrt(dx * dx + dy * dy + dz * dz) || 1;
        velocities[ix] += (dx / dist) * 0.08;
        velocities[iy] += (dy / dist) * 0.08;
        velocities[iz] += (dz / dist) * 0.08;
      }
    },
    dispose() {
      cancelAnimationFrame(animId);
      resizeObserver.disconnect();
      renderer.dispose();
    },
  };
```

- [ ] **Step 5: Commit**

```bash
git add frontend/src/orb.ts
git commit -m "feat: orb setWaking/setExpanding/surge for cinematic wake sequence"
```

---

### Task 6: frontend/src/main.ts — wire boot_welcome + build check

**Files:**
- Modify: `frontend/src/main.ts` — import `playBootSound`, handle `boot_welcome`, update `boot_start` + `boot_progress`

- [ ] **Step 1: Add import for playBootSound**

Find the imports at the top of `main.ts`:

```typescript
import { createOrb, type OrbState } from "./orb";
```

Add after it:

```typescript
import { playBootSound } from "./sound";
```

- [ ] **Step 2: Add `boot_welcome` handler and update `boot_start` + `boot_progress`**

Find this block in `main.ts`:

```typescript
  } else if (msg.type === "boot_start") {
    showBootCard(msg.systems as string[]);
  } else if (msg.type === "boot_progress") {
    updateBootRow(
      msg.system as string,
      msg.status as "ok" | "error",
      msg.detail as string,
    );
  }
```

Replace with:

```typescript
  } else if (msg.type === "boot_welcome") {
    playBootSound();
    orb.setWaking();
  } else if (msg.type === "boot_start") {
    orb.setExpanding();
    showBootCard(msg.systems as string[]);
  } else if (msg.type === "boot_progress") {
    updateBootRow(
      msg.system as string,
      msg.status as "ok" | "error",
      msg.detail as string,
    );
    if ((msg.status as string) === "ok") {
      orb.surge();
    }
  }
```

- [ ] **Step 3: Run TypeScript type check**

```bash
cd /Users/shrikant.aher/jarvis/frontend && npm run build 2>&1 | tail -20
```

Expected: build succeeds with no TypeScript errors.

- [ ] **Step 4: Run all Python tests to confirm no regressions**

```bash
cd /Users/shrikant.aher/jarvis && source .venv/bin/activate && pytest tests/test_wake_listener.py tests/test_server_utils.py tests/test_server_rest.py -v 2>&1 | tail -20
```

Expected: all tests PASSED.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/main.ts
git commit -m "feat: wire boot_welcome → sound + orb collapse/expand/surge"
```

- [ ] **Step 6: Restart LaunchAgent to pick up wake_listener.py changes**

```bash
launchctl unload ~/Library/LaunchAgents/com.jarvis.wake.plist && launchctl load ~/Library/LaunchAgents/com.jarvis.wake.plist
```

Verify: `launchctl list | grep jarvis` shows a PID with exit code 0.

- [ ] **Step 7: Final integration commit**

```bash
cd /Users/shrikant.aher/jarvis && git add -A && git status
# Only commit if there are uncommitted changes
git diff --cached --name-only | grep -q . && git commit -m "feat: welcome home cinematic experience complete" || echo "all committed"
```

---

## Manual Smoke Test

After all tasks complete:

1. Make sure JARVIS server and frontend are **not** running
2. Double-clap twice, then say "wake up jarvis"
3. Expected sequence:
   - App opens
   - After ~2s: orb collapses dark
   - Boot sound plays (hum → sweep → three beeps)
   - Orb expands rapidly
   - Boot card appears, rows show ⟳ pending
   - Each row resolves ✓ — orb surges outward on each
   - JARVIS speaks: "Welcome home, sir. It's 22°C…"
4. Open the app again normally (no clap): should get the existing normal briefing, no boot sound, no orb collapse
