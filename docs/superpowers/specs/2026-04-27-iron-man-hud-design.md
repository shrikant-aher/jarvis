# JARVIS Iron Man HUD — Design Spec
**Date:** 2026-04-27

## Summary

Replace the current Three.js particle-cloud orb with a full-screen Iron Man / Stark Industries HUD. Two rendering layers: Three.js WebGL for 3D arc reactor rings and radar sweep, CSS/HTML DOM overlay for corner brackets, crosshairs, scan line, and data readouts.

---

## Architecture

### Layers

| Layer | File | Responsibility |
|---|---|---|
| Three.js WebGL canvas | `frontend/src/orb.ts` (full rebuild) | 3D arc reactor rings, satellite rings, radar sweep, arc reactor core glow, audio reactivity |
| DOM/CSS overlay | `frontend/src/hud.ts` (new) | Corner brackets, crosshairs, scan line, side satellite CSS rings, data readouts |
| Styles | `frontend/src/style.css` | ~60 lines of additions for HUD overlay |

### Interface contract (unchanged)

`orb.ts` exports the same `Orb` interface as today:

```ts
export interface Orb {
  setState(state: OrbState): void;
  setAnalyser(analyser: AnalyserNode): void;
  setWaking(): void;
  setExpanding(): void;
  surge(): void;
  dispose(): void;
}
```

`hud.ts` exports:

```ts
export interface Hud {
  setState(state: OrbState): void;
  dispose(): void;
}
export function createHud(): Hud;
```

`main.ts` calls `createHud()` alongside `createOrb()`. Both receive `setState()` calls on every transition. No other changes to `main.ts`.

---

## Three.js Scene (rebuilt orb.ts)

### Central arc reactor

Five concentric `TorusGeometry` rings:

| Ring | Radius | Tube | Rotation axis | Base speed |
|---|---|---|---|---|
| R1 (outer) | 28 | 0.25 | Y | 0.003 rad/frame |
| R2 | 22 | 0.20 | X | -0.004 |
| R3 | 17 | 0.18 | Z | 0.006 |
| R4 | 12 | 0.15 | XY diagonal | -0.005 |
| R5 (inner) | 7 | 0.12 | Y | 0.008 |

All use `MeshBasicMaterial` with `AdditiveBlending`, color `#4ca8e8`. R5 sits inside a `PointLight` (cyan, intensity 1.5, distance 40) that drives the arc reactor core glow.

A `SphereGeometry` (r=3) with emissive material sits at origin as the visible core.

### Satellite rings

Two small torus clusters, each made of 2 rings:

- **Cluster A** — 3D position `(-55, 30, -20)`, radii 10/7, spins on Y/X
- **Cluster B** — 3D position `(50, -28, -15)`, radii 8/5, spins on Z/Y

Satellite brightness is 55% of the main reactor. They share the same state speed multiplier.

### Radar sweep (thinking state only)

A `PlaneGeometry` (60×60) at Z=0 with a `ShaderMaterial`:

```glsl
// fragment shader: draws conic arc (0°–60° sweep wedge)
// uniform float uAngle — rotated each frame via mesh.rotation.z
// uniform float uOpacity — lerped in/out on state change
```

The plane rotates at 1.2 rad/s when thinking. Opacity lerps to 0.35 on enter, 0 on exit.

### Tick marks

`LineSegments` drawn as 24 short radial lines at R=31 (just outside R1). Every 6th tick is taller and brighter. Rotate with R1.

### Audio reactivity

Reads `AnalyserNode` FFT (128 bins) every frame:

| Signal | Bins | Effect |
|---|---|---|
| Bass | 0–8 | R1 scale pulse (`scale.setScalar(1 + bass * 0.15)`) |
| Mid | 8–24 | `PointLight` intensity (`1.5 + mid * 2`) |
| Speaking FFT | 8 evenly-spaced bins | Modulate R1–R3 tube radius per-frame via geometry update (ring "breathes" to voice) |

### State targets

Lerp rate 0.025/frame (same pattern as original code).

| State | Speed multiplier | Brightness | Radar | Ring deform | Core glow |
|---|---|---|---|---|---|
| idle | 0.3× | 40% | off | off | dim pulse |
| listening | 0.7× | 65% | off | off | steady glow |
| thinking | 1.5× | 75% | on | off | fast pulse |
| speaking | 1.0× | 80% | off | on (FFT) | surges to audio |

### Wake / expand / surge (unchanged behavior)

- `setWaking()` — collapses all rings to near-zero scale, zeroes rotations
- `setExpanding()` — switches to listening + fast lerp for 1.5s
- `surge()` — kicks all ring scales outward, decays via lerp

---

## DOM/CSS HUD Overlay (hud.ts)

`createHud()` appends `<div id="hud-overlay">` to `document.body`. All children are absolute-positioned inside it.

### Elements

**Corner brackets** — 4 `<div>` elements, each 20×20px with L-shaped CSS border (2 sides only). Positioned at 12px from each corner. Opacity: 0.3 (idle) → 0.6 (listening/thinking/speaking), 0.2s transition.

**Crosshairs** — 2 `<div>` elements: one full-width 1px horizontal line at 50% top, one full-height 1px vertical line at 50% left. Always visible at 8% opacity.

**Scan line** — 1px `<div>` with `background: linear-gradient(90deg, transparent, rgba(76,168,232,0.2), transparent)`. CSS animation `top: -2px → top: 100%` over 4s, infinite loop.

**Side satellite rings (CSS)** — 2 small `<div>` circles (48px and 36px diameter) with a spinning CSS border animation (one bright segment on an otherwise faint ring), positioned at vertical-center of the left and right edges.

**Data readouts** — 4 absolutely-positioned text blocks, 8px monospace, letter-spacing 1.5px, uppercase, `rgba(76,168,232,0.45)`:

| Position | Line 1 | Line 2 |
|---|---|---|
| Top-left (16px, 16px) | `SYS` | `ONLINE_` (blinking cursor) |
| Top-right (16px, 16px from right) | `V4.6` | `READY` |
| Bottom-left (16px, 40px from bottom) | `STATE` | `<current state>` |
| Bottom-right (16px, 40px from bottom) | `JARVIS` | `ACTIVE` |

`setState()` updates the bottom-left value text and transitions bracket opacity.

---

## Files Changed

| File | Change |
|---|---|
| `frontend/src/orb.ts` | Full rebuild — same exported interface |
| `frontend/src/hud.ts` | New file (~100 lines) |
| `frontend/src/style.css` | ~60 lines added for `#hud-overlay` and children |
| `frontend/src/main.ts` | Import `createHud`, call `hud.setState()` alongside `orb.setState()` |

`index.html` is unchanged — `hud.ts` injects its own div at runtime.

---

## Out of Scope

- No changes to WebSocket protocol, `server.py`, or voice pipeline
- No changes to settings panel, briefing card, or dashboard
- Existing `OrbState` type and all `main.ts` state machine logic unchanged
