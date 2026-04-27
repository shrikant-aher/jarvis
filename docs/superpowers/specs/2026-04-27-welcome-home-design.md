# Welcome Home Cinematic Experience Design

**Date:** 2026-04-27
**Status:** Approved

## Summary

When the user wakes JARVIS via double clap + "wake up jarvis", the app opens with a cinematic Iron Man-style welcome: the orb collapses dark, a synthesized boot sound plays, the orb expands dramatically, "Welcome home, sir" is spoken, then systems check in one by one with each OK triggering an orb surge. Normal app opens (not via clap) are unaffected.

## Architecture

```
Double clap + "wake up jarvis"
        │
        ├── wake_listener.py
        │       ├── start server (if needed)
        │       ├── open app
        │       └── POST /api/wake  (after 2s delay)
        │
        ├── server.py
        │       ├── /api/wake → _wake_pending = True, _wake_pending_ts = now
        │       └── WebSocket connect → if _wake_pending within 15s:
        │               └── _send_briefing(ws, speak=True, welcome=True)
        │                       ├── send "boot_welcome"   → frontend: play sound + collapse orb
        │                       ├── send "boot_start"     → frontend: expand orb
        │                       ├── 5 parallel checks → "boot_progress" → frontend: surge orb
        │                       └── speak "Welcome home, sir. [pause] It's 22°C..."
        │
        └── frontend
                ├── boot_welcome → playBootSound() + orb.setWaking()
                ├── boot_start   → orb.setExpanding()
                └── boot_progress OK → orb.surge()
```

## Files Changed

| File | Change |
|---|---|
| `wake_listener.py` | Add POST to `/api/wake` after `open_app()`, 2s delay |
| `server.py` | `_wake_pending` flag, `welcome` param on `_send_briefing` + `_build_speech` |
| `frontend/src/orb.ts` | `setWaking()`, `setExpanding()`, `surge()` public methods |
| `frontend/src/main.ts` | Handle `boot_welcome` message, call `playBootSound()` + orb methods |
| `frontend/src/sound.ts` | New file: `playBootSound()` — Web Audio API synthesized tones |

## Component Details

### wake_listener.py — launch_jarvis()

After `open_app()`, sleep 2s then:

```python
async def _post_wake():
    await asyncio.sleep(2)
    try:
        async with httpx.AsyncClient(verify=False) as client:
            headers = {}
            wake_key = os.getenv("JARVIS_WAKE_KEY", "")
            if wake_key:
                headers["X-Jarvis-Wake-Key"] = wake_key
            await client.post(f"{SERVER_URL}/api/wake", headers=headers, timeout=3.0)
    except Exception as exc:
        logging.warning(f"Could not POST wake signal: {exc}")
```

Since `wake_listener.py` is synchronous, run via `threading.Thread`.

### server.py

**New module-level vars:**
```python
_wake_pending: bool = False
_wake_pending_ts: float = 0.0
```

**`/api/wake` endpoint** — sets both vars (existing endpoint, just add the flag).

**WebSocket connect** — check flag before calling `_send_briefing`:
```python
welcome = False
if _wake_pending and (time.time() - _wake_pending_ts) < 15:
    _wake_pending = False
    welcome = True
    speak_greeting = True
_fire_and_forget(_send_briefing(websocket, speak=speak_greeting, welcome=welcome))
```

**`_build_speech(results, hour, welcome=False)`:**
- When `welcome=True`: opener = `"Welcome home, sir."` (replaces time-based greeting)
- Normal path unchanged

**`_send_briefing(ws, speak=True, welcome=False)`:**
- When `welcome=True`: send `{"type": "boot_welcome"}` before `boot_start`, then 0.5s delay before checks

### sound.ts (new file)

```typescript
export function playBootSound(): void {
    const ctx = new AudioContext();

    // 1. Low hum: 80Hz sine, fade in over 0.3s
    const hum = ctx.createOscillator();
    const humGain = ctx.createGain();
    hum.frequency.value = 80;
    humGain.gain.setValueAtTime(0, ctx.currentTime);
    humGain.gain.linearRampToValueAtTime(0.25, ctx.currentTime + 0.3);
    humGain.gain.linearRampToValueAtTime(0, ctx.currentTime + 1.0);
    hum.connect(humGain).connect(ctx.destination);
    hum.start(); hum.stop(ctx.currentTime + 1.0);

    // 2. Rising tone: 200→800Hz sweep over 0.8s
    const sweep = ctx.createOscillator();
    const sweepGain = ctx.createGain();
    sweep.frequency.setValueAtTime(200, ctx.currentTime + 0.1);
    sweep.frequency.linearRampToValueAtTime(800, ctx.currentTime + 0.9);
    sweepGain.gain.setValueAtTime(0.15, ctx.currentTime + 0.1);
    sweepGain.gain.linearRampToValueAtTime(0, ctx.currentTime + 1.0);
    sweep.connect(sweepGain).connect(ctx.destination);
    sweep.start(ctx.currentTime + 0.1); sweep.stop(ctx.currentTime + 1.0);

    // 3. Three confirmation beeps: 1200Hz, 50ms each
    [0.9, 1.0, 1.1].forEach((t) => {
        const beep = ctx.createOscillator();
        const beepGain = ctx.createGain();
        beep.frequency.value = 1200;
        beepGain.gain.setValueAtTime(0.2, ctx.currentTime + t);
        beepGain.gain.linearRampToValueAtTime(0, ctx.currentTime + t + 0.05);
        beep.connect(beepGain).connect(ctx.destination);
        beep.start(ctx.currentTime + t); beep.stop(ctx.currentTime + t + 0.06);
    });
}
```

### orb.ts — three new public methods

**`setWaking()`** — snap orb to collapsed dark state:
```typescript
setWaking(): void {
    // Instantly collapse targets
    targetRadius = 3;
    targetBrightness = 0.05;
    targetSize = 0.1;
    transitionEnergy = 0;
    // Zero out all velocities
    for (let i = 0; i < COUNT * 3; i++) vel[i] = 0;
}
```

**`setExpanding()`** — rapid expansion to listening state:
```typescript
setExpanding(): void {
    // Use listening-state targets but faster lerp for 1.5s
    expandingUntil = performance.now() + 1500;
}
```
In the animation loop: lerp rate = `expandingUntil > now ? 0.06 : 0.02`.

**`surge()`** — outward velocity kick to all particles:
```typescript
surge(): void {
    for (let i = 0; i < COUNT; i++) {
        const ix = i * 3, iy = ix + 1, iz = ix + 2;
        const dx = pos[ix], dy = pos[iy], dz = pos[iz];
        const dist = Math.sqrt(dx*dx + dy*dy + dz*dz) || 1;
        vel[ix] += (dx / dist) * 0.08;
        vel[iy] += (dy / dist) * 0.08;
        vel[iz] += (dz / dist) * 0.08;
    }
}
```

### main.ts — boot_welcome handler

```typescript
} else if (msg.type === "boot_welcome") {
    playBootSound();
    orb?.setWaking();
} else if (msg.type === "boot_start") {
    orb?.setExpanding();
    showBootCard(msg.systems as string[]);
} else if (msg.type === "boot_progress") {
    updateBootRow(msg.system as string, msg.status as "ok"|"error", msg.detail as string);
    if (msg.status === "ok") orb?.surge();
}
```

## Error Handling

| Scenario | Handling |
|---|---|
| POST `/api/wake` fails (server not ready) | `wake_listener` catches, logs warning — normal briefing on connect |
| Two rapid double-claps | Second POST refreshes `_wake_pending_ts` — one cinematic boot |
| Normal app open (no clap) | `_wake_pending` is False → existing behavior unchanged |
| Boot sound blocked by autoplay | Called inside WS message handler — AudioContext already unlocked |
| `setExpanding()` before `setWaking()` completes | Lerp overrides targets — expands from wherever it is |
| `surge()` during expansion | Kick adds to existing velocity — bigger surge, acceptable |
| `boot_welcome` before orb initialized | Null-guarded in `main.ts` with `orb?.` optional chaining |
