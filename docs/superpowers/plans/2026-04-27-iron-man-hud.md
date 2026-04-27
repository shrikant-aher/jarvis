# Iron Man HUD Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the JARVIS particle-cloud orb with a full-screen Iron Man HUD — concentric Three.js arc reactor rings, satellite ring clusters, radar sweep shader, and a CSS/HTML overlay with corner brackets, crosshairs, scan line, and data readouts.

**Architecture:** `orb.ts` is fully rebuilt (same exported `Orb` interface, no changes to `main.ts` callers). A new `hud.ts` injects a transparent `#hud-overlay` div over the canvas for all flat HUD chrome (brackets, labels, scan line). `main.ts` gets one new import and one extra `hud.setState()` call inside `transition()`.

**Tech Stack:** Three.js 0.183, TypeScript 5.7, Vite 6, CSS animations

---

## File Map

| File | Action | Purpose |
|---|---|---|
| `frontend/src/orb.ts` | Full rewrite | 3D arc reactor rings, satellite clusters, radar sweep, audio reactivity |
| `frontend/src/hud.ts` | Create | DOM/CSS overlay: brackets, crosshairs, scan line, satellite CSS rings, data labels |
| `frontend/src/style.css` | Append | ~80 lines of HUD overlay CSS |
| `frontend/src/main.ts` | 3-line edit | Import `createHud`, call `hud.setState()` in `transition()`, call `hud.dispose()` |

---

## Task 1: Scaffold new orb.ts skeleton

**Files:**
- Modify: `frontend/src/orb.ts` (full replace)

- [ ] **Step 1: Replace orb.ts with skeleton**

Replace the entire content of `frontend/src/orb.ts` with:

```typescript
import * as THREE from "three";

export type OrbState = "idle" | "listening" | "thinking" | "speaking";

export interface Orb {
  setState(state: OrbState): void;
  setAnalyser(analyser: AnalyserNode): void;
  setWaking(): void;
  setExpanding(): void;
  surge(): void;
  dispose(): void;
}

const RING_RADII  = [28, 22, 17, 12, 7]                    as const;
const RING_TUBES  = [0.25, 0.20, 0.18, 0.15, 0.12]         as const;
const RING_SPEEDS = [0.003, -0.004, 0.006, -0.005, 0.008]  as const;
const LERP_RATE   = 0.025;

const STATE_TARGETS = {
  idle:      { speedMult: 0.3,  brightness: 0.40, radarOpacity: 0.0,  deformAmt: 0.0 },
  listening: { speedMult: 0.7,  brightness: 0.65, radarOpacity: 0.0,  deformAmt: 0.0 },
  thinking:  { speedMult: 1.5,  brightness: 0.75, radarOpacity: 0.35, deformAmt: 0.0 },
  speaking:  { speedMult: 1.0,  brightness: 0.80, radarOpacity: 0.0,  deformAmt: 1.0 },
} as const;

export function createOrb(canvas: HTMLCanvasElement): Orb {
  // ── Renderer ─────────────────────────────────────────────────────────────
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
  renderer.setPixelRatio(devicePixelRatio);
  renderer.setClearColor(0x050508, 1);

  const scene  = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, canvas.clientWidth / canvas.clientHeight, 1, 1000);
  camera.position.z = 80;

  // ── Resize ────────────────────────────────────────────────────────────────
  function resize() {
    const w = canvas.clientWidth;
    const h = canvas.clientHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }
  const resizeObserver = new ResizeObserver(resize);
  resizeObserver.observe(canvas);
  resize();

  // State
  let currentState: OrbState = "idle";
  let analyserNode: AnalyserNode | null = null;
  const fftData  = new Uint8Array(128);
  let curSpeedMult    = 0.3;
  let curBrightness   = 0.40;
  let curRadarOpacity = 0.0;
  let curDeformAmt    = 0.0;
  let expandingUntil  = 0;
  let t = 0;

  // ── Animate ───────────────────────────────────────────────────────────────
  let animId = 0;
  function animate() {
    animId = requestAnimationFrame(animate);
    t++;
    renderer.render(scene, camera);
  }
  animate();

  return {
    setState(state) { currentState = state; },
    setAnalyser(a)  { analyserNode = a; },
    setWaking()     {},
    setExpanding()  { currentState = "listening"; expandingUntil = performance.now() + 1500; },
    surge()         {},
    dispose()       { cancelAnimationFrame(animId); resizeObserver.disconnect(); renderer.dispose(); },
  };
}
```

- [ ] **Step 2: Type-check**

```bash
cd /Users/shrikant.aher/jarvis/frontend && npx tsc --noEmit
```

Expected: no errors.

- [ ] **Step 3: Visual check — dark screen renders**

Start dev server if not running: `cd /Users/shrikant.aher/jarvis/frontend && npm run dev`
Open http://localhost:5173 — canvas should show a solid dark background with no errors in the browser console.

- [ ] **Step 4: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add frontend/src/orb.ts && git commit -m "feat: scaffold new orb.ts skeleton for Iron Man HUD"
```

---

## Task 2: Arc reactor rings + core sphere

**Files:**
- Modify: `frontend/src/orb.ts`

- [ ] **Step 1: Add ring material helper and the 5 torus rings**

Inside `createOrb`, after the `resize()` function definition and before the `// State` comment, insert:

```typescript
  // ── Ring material factory ─────────────────────────────────────────────────
  function mkRingMat(opacity: number): THREE.MeshBasicMaterial {
    return new THREE.MeshBasicMaterial({
      color: 0x4ca8e8,
      transparent: true,
      opacity,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
  }

  // ── Central rings R1–R5 ───────────────────────────────────────────────────
  const rings: THREE.Mesh[] = [];
  const ringMats: THREE.MeshBasicMaterial[] = [];
  for (let i = 0; i < 5; i++) {
    const mat  = mkRingMat(0.4);
    const mesh = new THREE.Mesh(
      new THREE.TorusGeometry(RING_RADII[i], RING_TUBES[i], 16, 100),
      mat,
    );
    rings.push(mesh);
    ringMats.push(mat);
    scene.add(mesh);
  }

  // ── Arc reactor core ──────────────────────────────────────────────────────
  const coreMat = new THREE.MeshBasicMaterial({
    color: 0x7dd3f0, transparent: true, opacity: 0.9,
    blending: THREE.AdditiveBlending, depthWrite: false,
  });
  const coreSphere = new THREE.Mesh(new THREE.SphereGeometry(3, 16, 16), coreMat);
  scene.add(coreSphere);

  const glowMat = new THREE.MeshBasicMaterial({
    color: 0x4ca8e8, transparent: true, opacity: 0.25,
    blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.BackSide,
  });
  const glowSphere = new THREE.Mesh(new THREE.SphereGeometry(7, 16, 16), glowMat);
  scene.add(glowSphere);
```

- [ ] **Step 2: Type-check**

```bash
cd /Users/shrikant.aher/jarvis/frontend && npx tsc --noEmit
```

Expected: no errors.

- [ ] **Step 3: Visual check — 5 cyan rings + glowing center**

Reload http://localhost:5173. Five concentric cyan torus rings and a glowing sphere should be visible centered on the dark background (static, no animation yet).

- [ ] **Step 4: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add frontend/src/orb.ts && git commit -m "feat: add arc reactor rings and core sphere"
```

---

## Task 3: Tick marks ring

**Files:**
- Modify: `frontend/src/orb.ts`

- [ ] **Step 1: Add tick marks after the core sphere block**

After the `glowSphere` lines (still before `// State`), insert:

```typescript
  // ── Tick marks ────────────────────────────────────────────────────────────
  const NUM_TICKS  = 24;
  const TICK_OUTER = 31;
  const tickPos: number[] = [];
  for (let i = 0; i < NUM_TICKS; i++) {
    const angle    = (i / NUM_TICKS) * Math.PI * 2;
    const isMajor  = i % 6 === 0;
    const innerR   = TICK_OUTER - (isMajor ? 4 : 2);
    tickPos.push(
      Math.cos(angle) * innerR,   Math.sin(angle) * innerR,   0,
      Math.cos(angle) * TICK_OUTER, Math.sin(angle) * TICK_OUTER, 0,
    );
  }
  const tickGeo = new THREE.BufferGeometry();
  tickGeo.setAttribute("position", new THREE.Float32BufferAttribute(tickPos, 3));
  const tickMat = new THREE.LineBasicMaterial({
    color: 0x4ca8e8, transparent: true, opacity: 0.45,
    blending: THREE.AdditiveBlending, depthWrite: false,
  });
  const ticks = new THREE.LineSegments(tickGeo, tickMat);
  scene.add(ticks);
```

- [ ] **Step 2: Type-check and visual check**

```bash
cd /Users/shrikant.aher/jarvis/frontend && npx tsc --noEmit
```

Reload http://localhost:5173. A ring of 24 tick marks should appear just outside the outermost torus. Every 6th tick is longer.

- [ ] **Step 3: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add frontend/src/orb.ts && git commit -m "feat: add HUD tick marks ring"
```

---

## Task 4: Satellite ring clusters

**Files:**
- Modify: `frontend/src/orb.ts`

- [ ] **Step 1: Add satellite clusters after tick marks block**

After the `ticks` lines (still before `// State`), insert:

```typescript
  // ── Satellite ring clusters ───────────────────────────────────────────────
  const satMeshes: THREE.Mesh[] = [];
  const satMats:   THREE.MeshBasicMaterial[] = [];

  function addSatCluster(px: number, py: number, pz: number, r1: number, r2: number) {
    const specs: [number, number][] = [[r1, 0.15], [r2, 0.12]];
    return specs.map(([r, tube]) => {
      const mat  = mkRingMat(0.22);
      const mesh = new THREE.Mesh(new THREE.TorusGeometry(r, tube, 8, 64), mat);
      mesh.position.set(px, py, pz);
      scene.add(mesh);
      satMeshes.push(mesh);
      satMats.push(mat);
      return mesh;
    });
  }

  const [sa1, sa2] = addSatCluster(-55, 30, -20, 10, 7);
  const [sb1, sb2] = addSatCluster( 50, -28, -15,  8, 5);
```

- [ ] **Step 2: Type-check and visual check**

```bash
cd /Users/shrikant.aher/jarvis/frontend && npx tsc --noEmit
```

Reload http://localhost:5173. Two smaller ring pairs should appear: one in the upper-left area and one in the lower-right area of the screen.

- [ ] **Step 3: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add frontend/src/orb.ts && git commit -m "feat: add satellite ring clusters"
```

---

## Task 5: Radar sweep shader

**Files:**
- Modify: `frontend/src/orb.ts`

- [ ] **Step 1: Add radar sweep plane after satellite clusters**

After the `addSatCluster` calls (still before `// State`), insert:

```typescript
  // ── Radar sweep (thinking state) ──────────────────────────────────────────
  const radarUniforms = {
    uSweepAngle: { value: 0.0 },
    uOpacity:    { value: 0.35 },  // start visible for testing
  };
  const radarMat = new THREE.ShaderMaterial({
    uniforms: radarUniforms,
    vertexShader: `
      varying vec2 vPos;
      void main() {
        vPos = position.xy;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      uniform float uSweepAngle;
      uniform float uOpacity;
      varying vec2 vPos;
      #define TAU 6.28318530718
      void main() {
        float dist = length(vPos);
        if (dist > 28.0 || dist < 3.0) discard;
        float angle = atan(vPos.y, vPos.x);
        float diff  = mod(uSweepAngle - angle + TAU, TAU);
        float sweep = 1.047;
        if (diff > sweep) discard;
        float fade = 1.0 - diff / sweep;
        gl_FragColor = vec4(0.298, 0.659, 0.91, fade * 0.4 * uOpacity);
      }
    `,
    transparent: true,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    side: THREE.DoubleSide,
  });
  const radarMesh = new THREE.Mesh(new THREE.PlaneGeometry(62, 62), radarMat);
  scene.add(radarMesh);
```

- [ ] **Step 2: Type-check and visual check**

```bash
cd /Users/shrikant.aher/jarvis/frontend && npx tsc --noEmit
```

Reload http://localhost:5173. A static cyan wedge (~60°) should be visible overlaid on the rings. This confirms the shader compiles and renders correctly.

- [ ] **Step 3: Set initial opacity to 0 (hidden until thinking state)**

Change `uOpacity: { value: 0.35 }` → `uOpacity: { value: 0.0 }`. The wedge disappears — it will be driven by state in the next task.

- [ ] **Step 4: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add frontend/src/orb.ts && git commit -m "feat: add radar sweep shader for thinking state"
```

---

## Task 6: Animation loop + state machine

**Files:**
- Modify: `frontend/src/orb.ts`

- [ ] **Step 1: Replace the animate() function**

Replace the existing minimal `animate()` function (the one that just does `t++; renderer.render(...)`) with:

```typescript
  function animate() {
    animId = requestAnimationFrame(animate);
    t++;

    // ── Audio analysis ──────────────────────────────────────────────────────
    let bass = 0, mid = 0;
    if (analyserNode) {
      analyserNode.getByteFrequencyData(fftData);
      for (let i = 0;  i < 8;  i++) bass += fftData[i];
      for (let i = 8;  i < 24; i++) mid  += fftData[i];
      bass /= 8  * 255;
      mid  /= 16 * 255;
    }

    // ── Lerp state targets ──────────────────────────────────────────────────
    const tgt  = STATE_TARGETS[currentState];
    const rate = expandingUntil > performance.now() ? 0.07 : LERP_RATE;
    curSpeedMult    += (tgt.speedMult    - curSpeedMult)    * rate;
    curBrightness   += (tgt.brightness   - curBrightness)   * rate;
    curRadarOpacity += (tgt.radarOpacity - curRadarOpacity) * rate;
    curDeformAmt    += (tgt.deformAmt    - curDeformAmt)    * rate;

    // ── Ring rotations ──────────────────────────────────────────────────────
    rings[0].rotation.y += RING_SPEEDS[0] * curSpeedMult;
    rings[1].rotation.x += RING_SPEEDS[1] * curSpeedMult;
    rings[2].rotation.z += RING_SPEEDS[2] * curSpeedMult;
    rings[3].rotation.x += RING_SPEEDS[3] * curSpeedMult * 0.7;
    rings[3].rotation.y += RING_SPEEDS[3] * curSpeedMult * 0.7;
    rings[4].rotation.y += RING_SPEEDS[4] * curSpeedMult;
    ticks.rotation.z    += 0.002 * curSpeedMult;

    // ── Satellite rotations ─────────────────────────────────────────────────
    sa1.rotation.y +=  0.008 * curSpeedMult;
    sa2.rotation.x -= 0.010 * curSpeedMult;
    sb1.rotation.z +=  0.009 * curSpeedMult;
    sb2.rotation.y -= 0.007 * curSpeedMult;

    // ── Brightness ──────────────────────────────────────────────────────────
    ringMats.forEach(m  => { m.opacity = curBrightness; });
    satMats.forEach(m   => { m.opacity = curBrightness * 0.55; });
    tickMat.opacity     = curBrightness * 0.5;

    // ── Core glow ───────────────────────────────────────────────────────────
    coreMat.opacity = 0.7 + mid * 0.3  + Math.sin(t * 0.05) * 0.1 * curBrightness;
    glowMat.opacity = 0.15 + mid * 0.25 + Math.sin(t * 0.05) * 0.08;

    // ── Bass → R1 scale pulse ────────────────────────────────────────────────
    rings[0].scale.setScalar(1 + bass * 0.15);

    // ── Speaking deform: rings 1–3 elliptical scale ─────────────────────────
    if (curDeformAmt > 0.01 && analyserNode) {
      const BINS = [0, 16, 32, 48, 64, 80, 96, 112];
      let fftSum = 0;
      BINS.forEach(b => { fftSum += fftData[b]; });
      const d = (fftSum / (8 * 255)) * curDeformAmt;
      rings[1].scale.set(1 + d * 0.15, 1 - d * 0.10, 1);
      rings[2].scale.set(1 - d * 0.12, 1 + d * 0.08, 1);
      rings[3].scale.set(1 + d * 0.10, 1 - d * 0.07, 1);
    } else {
      [1, 2, 3].forEach(i => {
        rings[i].scale.x += (1 - rings[i].scale.x) * 0.05;
        rings[i].scale.y += (1 - rings[i].scale.y) * 0.05;
      });
    }

    // ── Radar sweep ─────────────────────────────────────────────────────────
    radarUniforms.uOpacity.value = curRadarOpacity;
    if (curRadarOpacity > 0.01) {
      radarUniforms.uSweepAngle.value += 0.02 * curSpeedMult;
    }

    // ── Camera gentle drift ──────────────────────────────────────────────────
    camera.position.x = Math.sin(t * 0.015) * 4;
    camera.position.y = Math.cos(t * 0.020) * 2;
    camera.lookAt(0, 0, 0);

    renderer.render(scene, camera);
  }
```

- [ ] **Step 2: Type-check**

```bash
cd /Users/shrikant.aher/jarvis/frontend && npx tsc --noEmit
```

Expected: no errors.

- [ ] **Step 3: Visual check — all 4 states**

With the dev server running, open the browser console and test each state by temporarily calling orb.setState from the console, or just watch that the rings animate smoothly at idle speed. The radar sweep is driven by state so it won't appear yet without a real state transition, but the rings should be rotating.

Also verify: the `transition()` function in `main.ts` calls `orb.setState()` on every state change — so connecting to the backend and speaking will exercise the states.

- [ ] **Step 4: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add frontend/src/orb.ts && git commit -m "feat: wire animation loop and state machine lerp"
```

---

## Task 7: Wake / expand / surge

**Files:**
- Modify: `frontend/src/orb.ts`

- [ ] **Step 1: Replace the stub methods in the returned object**

In the `return { ... }` block, replace the stub `setWaking`, `setExpanding`, and `surge` with:

```typescript
    setWaking() {
      curSpeedMult    = 0.05;
      curBrightness   = 0.05;
      curRadarOpacity = 0;
      curDeformAmt    = 0;
      rings.forEach(r     => r.scale.setScalar(0.1));
      satMeshes.forEach(r => r.scale.setScalar(0.1));
    },
    setExpanding() {
      currentState   = "listening";
      expandingUntil = performance.now() + 1500;
    },
    surge() {
      rings.forEach(r     => { r.scale.multiplyScalar(1.3); });
      satMeshes.forEach(r => { r.scale.multiplyScalar(1.2); });
    },
```

- [ ] **Step 2: Type-check**

```bash
cd /Users/shrikant.aher/jarvis/frontend && npx tsc --noEmit
```

- [ ] **Step 3: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add frontend/src/orb.ts && git commit -m "feat: implement setWaking/setExpanding/surge for HUD"
```

---

## Task 8: HUD CSS additions

**Files:**
- Modify: `frontend/src/style.css`

- [ ] **Step 1: Append HUD overlay CSS to style.css**

Append the following to the end of `frontend/src/style.css`:

```css
/* ── HUD Overlay ─────────────────────────────────────────────────────────── */

#hud-overlay {
  position: fixed;
  inset: 0;
  pointer-events: none;
  z-index: 10;
}

/* Corner brackets */
.hud-bracket {
  position: absolute;
  width: 20px;
  height: 20px;
  opacity: 0.3;
  transition: opacity 0.4s ease;
}
.hud-bracket-active { opacity: 0.6; }
.hud-bracket-tl { top: 12px;    left: 12px;  border-top: 1px solid #4ca8e8; border-left: 1px solid #4ca8e8; }
.hud-bracket-tr { top: 12px;    right: 12px; border-top: 1px solid #4ca8e8; border-right: 1px solid #4ca8e8; }
.hud-bracket-bl { bottom: 12px; left: 12px;  border-bottom: 1px solid #4ca8e8; border-left: 1px solid #4ca8e8; }
.hud-bracket-br { bottom: 12px; right: 12px; border-bottom: 1px solid #4ca8e8; border-right: 1px solid #4ca8e8; }

/* Crosshairs */
.hud-crosshair { position: absolute; background: rgba(76, 168, 232, 0.08); }
.hud-crosshair-h { top: 50%; left: 0; right: 0; height: 1px; }
.hud-crosshair-v { left: 50%; top: 0; bottom: 0; width: 1px; }

/* Scan line */
.hud-scanline {
  position: absolute;
  left: 0; right: 0;
  height: 1px;
  background: linear-gradient(90deg, transparent 0%, rgba(76, 168, 232, 0.25) 50%, transparent 100%);
  animation: hud-scan 4s linear infinite;
}
@keyframes hud-scan {
  from { top: -2px; }
  to   { top: 100%; }
}

/* Side satellite rings */
.hud-satring {
  position: absolute;
  top: 50%;
  border-radius: 50%;
}
.hud-satring-left {
  width: 48px; height: 48px;
  left: 16px;
  transform: translateY(-50%);
  border: 1px solid rgba(76, 168, 232, 0.15);
  border-top-color: rgba(76, 168, 232, 0.55);
  animation: hud-ring-cw 6s linear infinite;
}
.hud-satring-right {
  width: 36px; height: 36px;
  right: 20px;
  transform: translateY(-50%);
  border: 1px solid rgba(76, 168, 232, 0.12);
  border-bottom-color: rgba(76, 168, 232, 0.5);
  animation: hud-ring-ccw 8s linear infinite;
}
@keyframes hud-ring-cw  { to { transform: translateY(-50%) rotate(360deg);  } }
@keyframes hud-ring-ccw { to { transform: translateY(-50%) rotate(-360deg); } }

/* Data readouts */
.hud-label {
  position: absolute;
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-family: "SF Mono", "Menlo", "Courier New", monospace;
  font-size: 8px;
  letter-spacing: 1.5px;
  text-transform: uppercase;
  line-height: 1.4;
}
.hud-label-key { color: rgba(76, 168, 232, 0.35); }
.hud-label-val { color: rgba(76, 168, 232, 0.65); }
.hud-label-tl { top: 40px;    left: 40px; }
.hud-label-tr { top: 40px;    right: 40px; text-align: right; }
.hud-label-bl { bottom: 40px; left: 40px; }
.hud-label-br { bottom: 40px; right: 40px; text-align: right; }

/* Blinking cursor */
.hud-cursor {
  display: inline-block;
  animation: hud-blink 1.2s step-end infinite;
}
@keyframes hud-blink { 0%, 100% { opacity: 1; } 50% { opacity: 0; } }
```

- [ ] **Step 2: Type-check (CSS has no tsc, just verify dev server hot-reloads without error)**

Reload http://localhost:5173 — no console errors.

- [ ] **Step 3: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add frontend/src/style.css && git commit -m "feat: add HUD overlay CSS"
```

---

## Task 9: Create hud.ts

**Files:**
- Create: `frontend/src/hud.ts`

- [ ] **Step 1: Create hud.ts**

Create `frontend/src/hud.ts` with this content:

```typescript
import type { OrbState } from "./orb";

export interface Hud {
  setState(state: OrbState): void;
  dispose(): void;
}

export function createHud(): Hud {
  const overlay = document.createElement("div");
  overlay.id = "hud-overlay";
  document.body.appendChild(overlay);

  // ── Corner brackets ───────────────────────────────────────────────────────
  const brackets = (["tl", "tr", "bl", "br"] as const).map(pos => {
    const el = document.createElement("div");
    el.className = `hud-bracket hud-bracket-${pos}`;
    overlay.appendChild(el);
    return el;
  });

  // ── Crosshairs ────────────────────────────────────────────────────────────
  (["h", "v"] as const).forEach(axis => {
    const el = document.createElement("div");
    el.className = `hud-crosshair hud-crosshair-${axis}`;
    overlay.appendChild(el);
  });

  // ── Scan line ─────────────────────────────────────────────────────────────
  const scanLine = document.createElement("div");
  scanLine.className = "hud-scanline";
  overlay.appendChild(scanLine);

  // ── Side satellite rings ──────────────────────────────────────────────────
  (["left", "right"] as const).forEach(side => {
    const el = document.createElement("div");
    el.className = `hud-satring hud-satring-${side}`;
    overlay.appendChild(el);
  });

  // ── Data readouts ─────────────────────────────────────────────────────────
  function makeLabel(cls: string, keyText: string, valHTML: string): HTMLSpanElement {
    const wrap = document.createElement("div");
    wrap.className = `hud-label ${cls}`;
    wrap.innerHTML =
      `<span class="hud-label-key">${keyText}</span>` +
      `<span class="hud-label-val">${valHTML}</span>`;
    overlay.appendChild(wrap);
    return wrap.querySelector(".hud-label-val") as HTMLSpanElement;
  }

  makeLabel("hud-label-tl", "SYS",    `ONLINE<span class="hud-cursor">_</span>`);
  makeLabel("hud-label-tr", "V4.6",   "READY");
  const stateVal = makeLabel("hud-label-bl", "STATE", "idle");
  makeLabel("hud-label-br", "JARVIS", "ACTIVE");

  // ── State ─────────────────────────────────────────────────────────────────
  function setState(state: OrbState) {
    stateVal.textContent = state;
    const isActive = state !== "idle";
    brackets.forEach(b => b.classList.toggle("hud-bracket-active", isActive));
  }

  return {
    setState,
    dispose() { overlay.remove(); },
  };
}
```

- [ ] **Step 2: Type-check**

```bash
cd /Users/shrikant.aher/jarvis/frontend && npx tsc --noEmit
```

Expected: no errors. (hud.ts is not yet imported anywhere so this just validates the file itself.)

- [ ] **Step 3: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add frontend/src/hud.ts && git commit -m "feat: create HUD DOM overlay module"
```

---

## Task 10: Wire hud.ts into main.ts

**Files:**
- Modify: `frontend/src/main.ts`

- [ ] **Step 1: Add import at top of main.ts**

After the existing import block (after the last `import` line), add:

```typescript
import { createHud } from "./hud";
```

- [ ] **Step 2: Instantiate hud after orb**

The current line is:
```typescript
const orb = createOrb(canvas);
```

Add immediately after it:
```typescript
const hud = createHud();
```

- [ ] **Step 3: Call hud.setState inside transition()**

The `transition()` function contains:
```typescript
  orb.setState(orbMap[next]);
```

Add one line immediately after it:
```typescript
  hud.setState(orbMap[next]);
```

- [ ] **Step 4: Type-check**

```bash
cd /Users/shrikant.aher/jarvis/frontend && npx tsc --noEmit
```

Expected: no errors.

- [ ] **Step 5: Visual check — full HUD**

Reload http://localhost:5173. Verify all of the following are visible:
- Four corner brackets (dim at idle)
- Faint crosshair lines through screen center
- Scan line animating top → bottom
- Two spinning CSS satellite rings at left/right edges
- Four data readouts in corners (SYS/ONLINE_, V4.6/READY, STATE/idle, JARVIS/ACTIVE)
- Central Three.js arc reactor rings rotating
- Satellite Three.js ring clusters in upper-left and lower-right

Connect to the backend. On first speech: brackets brighten, STATE label updates to "listening" → "thinking" → "speaking". Radar sweep appears during thinking.

- [ ] **Step 6: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add frontend/src/main.ts && git commit -m "feat: wire HUD overlay into main state machine"
```

---

## Task 11: Polish + .gitignore

**Files:**
- Modify: `frontend/src/style.css` (if any label position tweaks needed)
- Modify: `.gitignore`

- [ ] **Step 1: Add .superpowers to .gitignore**

Check if `.superpowers/` is already in `.gitignore`:

```bash
grep -n superpowers /Users/shrikant.aher/jarvis/.gitignore 2>/dev/null || echo "not found"
```

If not found, append:

```bash
echo ".superpowers/" >> /Users/shrikant.aher/jarvis/.gitignore
```

- [ ] **Step 2: Adjust label positions if they overlap controls**

The top-right data label (`hud-label-tr`, at `top: 40px; right: 40px`) may overlap the existing `#controls` buttons (also top-right at `top: 16px; right: 16px`). If they collide visually, change in `style.css`:

```css
.hud-label-tr { top: 40px; right: 80px; text-align: right; }
```

- [ ] **Step 3: Final visual pass — verify all 4 states look correct**

Exercise each state manually by talking to JARVIS:
- **Idle:** Rings slow, dim, brackets 30% opacity, STATE shows "idle"
- **Listening:** Rings medium speed, brighter, brackets 60%, STATE shows "listening"
- **Thinking:** Rings fast, radar sweep rotating, STATE shows "thinking"
- **Speaking:** Rings deform to voice audio, STATE shows "speaking"

- [ ] **Step 4: Commit**

```bash
cd /Users/shrikant.aher/jarvis && git add .gitignore frontend/src/style.css && git commit -m "chore: add .superpowers to .gitignore, polish HUD label positions"
```

---

## Self-Review Checklist

**Spec coverage:**
- [x] Five concentric torus rings (radii 28/22/17/12/7) — Task 2
- [x] Rotation axes and base speeds per ring — Task 6
- [x] Core sphere + glow sphere — Task 2
- [x] Tick marks (24, every 6th major) at R=31 — Task 3
- [x] Satellite clusters A (-55,30,-20) r=10/7 and B (50,-28,-15) r=8/5 — Task 4
- [x] Radar sweep ShaderMaterial, 60° conic, thinking state — Tasks 5 + 6
- [x] State targets table (speedMult / brightness / radarOpacity / deformAmt) — Task 6
- [x] Audio: bass→R1 scale, mid→core glow, speaking→deform rings 1-3 — Task 6
- [x] setWaking / setExpanding / surge — Task 7
- [x] Corner brackets (4, L-shaped, opacity transitions) — Tasks 8 + 9
- [x] Crosshairs (H + V, 8% opacity) — Tasks 8 + 9
- [x] Scan line (4s loop) — Tasks 8 + 9
- [x] Side CSS satellite rings (left 48px CW, right 36px CCW) — Tasks 8 + 9
- [x] Data readouts (4 corners, 8px mono, uppercase) — Tasks 8 + 9
- [x] STATE label updates on transition — Task 10
- [x] Brackets brighten on active states — Task 9
- [x] main.ts wired: createHud() + hud.setState() in transition() — Task 10
- [x] Same Orb interface, main.ts minimal change — Task 1
