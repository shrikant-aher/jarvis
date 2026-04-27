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

const STATE_TARGETS = {
  idle:      { radius: 28, speed: 0.2, brightness: 0.5, size: 0.35, lines: 0.15, electrons: 0 },
  listening: { radius: 22, speed: 0.3, brightness: 0.65, size: 0.4, lines: 0.4, electrons: 0 },
  thinking:  { radius: 16, speed: 0.5, brightness: 0.7, size: 0.3, lines: 1.0, electrons: 0.015 },
  speaking:  { radius: 18, speed: 0.2, brightness: 0.7, size: 0.4, lines: 0.8, electrons: 0 },
} as const;

const COLOR_DEFAULT  = new THREE.Color("#4ca8e8");
const COLOR_THINKING = new THREE.Color("#6ec4ff");
const COLOR_SPEAKING = new THREE.Color("#5ab8f0");

const N_PARTICLES = 2000;
const MAX_LINES   = 8000;
const MAX_ELECTRONS = 200;
const LERP_RATE   = 0.02;
const COLOR_LERP  = 0.015;

export function createOrb(canvas: HTMLCanvasElement): Orb {
  // ── Renderer ──────────────────────────────────────────────────────────────
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
  renderer.setPixelRatio(devicePixelRatio);
  renderer.setClearColor(0x050508);

  const scene  = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, canvas.clientWidth / canvas.clientHeight, 1, 1000);
  camera.position.z = 80;

  // ── Particles ─────────────────────────────────────────────────────────────
  const positions  = new Float32Array(N_PARTICLES * 3);
  const velocities = new Float32Array(N_PARTICLES * 3);
  const phases     = new Float32Array(N_PARTICLES);

  for (let i = 0; i < N_PARTICLES; i++) {
    const theta = Math.random() * Math.PI * 2;
    const phi   = Math.acos(2 * Math.random() - 1);
    const r     = Math.pow(Math.random(), 0.5) * 25;
    positions[i * 3]     = r * Math.sin(phi) * Math.cos(theta);
    positions[i * 3 + 1] = r * Math.sin(phi) * Math.sin(theta);
    positions[i * 3 + 2] = r * Math.cos(phi);
    phases[i] = Math.random() * 1000;
  }

  const particleGeo = new THREE.BufferGeometry();
  particleGeo.setAttribute("position", new THREE.BufferAttribute(positions, 3));

  const particleMat = new THREE.PointsMaterial({
    color: COLOR_DEFAULT.clone(),
    size: 0.4,
    transparent: true,
    opacity: 0.6,
    sizeAttenuation: true,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });

  const particles = new THREE.Points(particleGeo, particleMat);
  scene.add(particles);

  // ── Connection lines ───────────────────────────────────────────────────────
  const linePositions = new Float32Array(MAX_LINES * 6);
  const lineGeo = new THREE.BufferGeometry();
  lineGeo.setAttribute("position", new THREE.BufferAttribute(linePositions, 3));
  const lineMat = new THREE.LineBasicMaterial({
    color: COLOR_DEFAULT.clone(),
    transparent: true,
    opacity: 0,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const lines = new THREE.LineSegments(lineGeo, lineMat);
  scene.add(lines);

  // ── Electrons (thinking state) ─────────────────────────────────────────────
  const electronPos = new Float32Array(MAX_ELECTRONS * 3);
  const electronGeo = new THREE.BufferGeometry();
  electronGeo.setAttribute("position", new THREE.BufferAttribute(electronPos, 3));
  const electronMat = new THREE.PointsMaterial({
    color: 0xffffff, size: 0.8, transparent: true, opacity: 0,
    blending: THREE.AdditiveBlending, depthWrite: false,
  });
  const electronPoints = new THREE.Points(electronGeo, electronMat);
  scene.add(electronPoints);

  // ── State ─────────────────────────────────────────────────────────────────
  let currentState: OrbState = "idle";
  let analyserNode: AnalyserNode | null = null;
  const fftData = new Uint8Array(128);

  let curRadius     = 28;
  let curSpeed      = 0.2;
  let curBrightness = 0.5;
  let curSize       = 0.35;
  let curLines      = 0.15;
  let curElectrons  = 0;

  let transitionEnergy = 0;
  let expandingUntil = 0; // timestamp (ms) until fast-lerp expansion is active
  let cloudZ    = 0;
  let cloudZVel = 0;

  // Active electrons: [{startX,startY,startZ,endX,endY,endZ,t,speed}]
  type Electron = { sx:number; sy:number; sz:number; ex:number; ey:number; ez:number; t:number; spd:number };
  const activeElectrons: Electron[] = [];
  let electronSpawnTimer = 0;

  const currentColor = COLOR_DEFAULT.clone();
  let t = 0;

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

  // ── Animate ───────────────────────────────────────────────────────────────
  let animId = 0;

  function animate() {
    animId = requestAnimationFrame(animate);
    t++;

    // Audio analysis
    let bass = 0;
    let mid  = 0;
    if (analyserNode) {
      analyserNode.getByteFrequencyData(fftData);
      for (let i = 0; i < 8;  i++) bass += fftData[i];
      for (let i = 8; i < 24; i++) mid  += fftData[i];
      bass /= 8 * 255;
      mid  /= 16 * 255;
    }

    // Lerp state targets
    const tgt = STATE_TARGETS[currentState];
    const lerpRate = expandingUntil > performance.now() ? 0.06 : LERP_RATE;
    curRadius     += (tgt.radius     - curRadius)     * lerpRate;
    curSpeed      += (tgt.speed      - curSpeed)      * lerpRate;
    curBrightness += (tgt.brightness - curBrightness) * lerpRate;
    curSize       += (tgt.size       - curSize)       * lerpRate;
    curLines      += (tgt.lines      - curLines)      * lerpRate;
    curElectrons  += (tgt.electrons  - curElectrons)  * lerpRate;

    // Color lerp
    const targetColor = currentState === "thinking" ? COLOR_THINKING
                      : currentState === "speaking"  ? COLOR_SPEAKING
                      : COLOR_DEFAULT;
    currentColor.lerp(targetColor, COLOR_LERP);
    (particleMat.color as THREE.Color).copy(currentColor);
    (lineMat.color     as THREE.Color).copy(currentColor);

    // Transition energy
    transitionEnergy *= 0.985;

    // Depth Z breathing
    let zTarget: number;
    if (currentState === "thinking") {
      zTarget = Math.sin(t * 0.3) * 15 + Math.sin(t * 0.9) * 6;
    } else if (currentState === "speaking") {
      zTarget = Math.sin(t * 0.15) * 6 - bass * 10;
    } else {
      zTarget = Math.sin(t * 0.12) * 8;
    }
    cloudZVel += (zTarget - cloudZ) * 0.008;
    cloudZVel *= 0.94;
    cloudZ    += cloudZVel;

    // Particle physics
    const pos = (particleGeo.attributes["position"] as THREE.BufferAttribute).array as Float32Array;
    for (let i = 0; i < N_PARTICLES; i++) {
      const ix = i * 3, iy = ix + 1, iz = ix + 2;
      const x = pos[ix], y = pos[iy], z = pos[iz];
      const ph = phases[i];

      // Sine/cosine noise
      velocities[ix] += Math.sin(t * 0.05 + ph) * 0.001 * curSpeed;
      velocities[iy] += Math.cos(t * 0.06 + ph * 1.3) * 0.001 * curSpeed;
      velocities[iz] += Math.sin(t * 0.055 + ph * 0.7) * 0.001 * curSpeed;

      // Position-influenced noise
      velocities[ix] += Math.sin(t * 0.02 + ph * 2.1 + y * 0.1) * 0.0008 * curSpeed;
      velocities[iy] += Math.cos(t * 0.025 + ph * 1.7 + z * 0.1) * 0.0008 * curSpeed;
      velocities[iz] += Math.sin(t * 0.022 + ph * 0.9 + x * 0.1) * 0.0008 * curSpeed;

      // Transition tumble
      if (transitionEnergy > 0.01) {
        velocities[ix] += transitionEnergy * 0.012 * Math.sin(t * 1.7);
        velocities[iy] += transitionEnergy * 0.015;
        velocities[iz] += transitionEnergy * 0.008 * Math.cos(t * 1.3);
      }

      // Central attraction toward (0, 0, cloudZ)
      const dx = x, dy = y, dz = z - cloudZ;
      const dist = Math.sqrt(dx*dx + dy*dy + dz*dz) || 0.01;
      const pull = Math.max(0, dist - curRadius) * 0.002 + 0.0003;
      velocities[ix] -= (dx / dist) * pull;
      velocities[iy] -= (dy / dist) * pull;
      velocities[iz] -= (dz / dist) * pull;

      // Bass response: push outward
      if (bass > 0.05) {
        velocities[ix] += (dx / dist) * bass * 0.02;
        velocities[iy] += (dy / dist) * bass * 0.02;
        velocities[iz] += (dz / dist) * bass * 0.02;
      }

      // Mid response (speaking only)
      if (currentState === "speaking" && mid > 0.1) {
        const pulse = Math.sin(t * 8 + ph);
        velocities[ix] += (dx / dist) * mid * 0.012 * pulse;
        velocities[iy] += (dy / dist) * mid * 0.012 * pulse;
      }

      // Drag
      velocities[ix] *= 0.992;
      velocities[iy] *= 0.992;
      velocities[iz] *= 0.992;

      pos[ix] = x + velocities[ix];
      pos[iy] = y + velocities[iy];
      pos[iz] = z + velocities[iz];
    }
    (particleGeo.attributes["position"] as THREE.BufferAttribute).needsUpdate = true;

    particleMat.opacity = curBrightness;
    particleMat.size    = curSize;

    // Connection lines
    const step = Math.max(1, Math.floor(N_PARTICLES / 600));
    const maxDist = 8 * (1 + bass * 0.5);
    const maxDistSq = maxDist * maxDist;
    let lineIdx = 0;

    outer: for (let i = 0; i < N_PARTICLES; i += step) {
      for (let j = i + step; j < N_PARTICLES; j += step) {
        if (lineIdx >= MAX_LINES) break outer;
        const ddx = pos[i*3]   - pos[j*3];
        const ddy = pos[i*3+1] - pos[j*3+1];
        const ddz = pos[i*3+2] - pos[j*3+2];
        if (ddx*ddx + ddy*ddy + ddz*ddz < maxDistSq) {
          linePositions[lineIdx*6]   = pos[i*3];
          linePositions[lineIdx*6+1] = pos[i*3+1];
          linePositions[lineIdx*6+2] = pos[i*3+2];
          linePositions[lineIdx*6+3] = pos[j*3];
          linePositions[lineIdx*6+4] = pos[j*3+1];
          linePositions[lineIdx*6+5] = pos[j*3+2];
          lineIdx++;
        }
      }
    }
    lineGeo.setDrawRange(0, lineIdx * 2);
    (lineGeo.attributes["position"] as THREE.BufferAttribute).needsUpdate = true;
    lineMat.opacity = curLines * 0.12;

    // Electrons (thinking state)
    if (currentState === "thinking") {
      electronSpawnTimer++;
      if (electronSpawnTimer > 60 && activeElectrons.length < 3 && lineIdx > 0) {
        electronSpawnTimer = 0;
        const li = Math.floor(Math.random() * lineIdx);
        activeElectrons.push({
          sx: linePositions[li*6], sy: linePositions[li*6+1], sz: linePositions[li*6+2],
          ex: linePositions[li*6+3], ey: linePositions[li*6+4], ez: linePositions[li*6+5],
          t: 0, spd: 0.003 + Math.random() * 0.003,
        });
      }
    }

    // Update electron positions
    for (let i = activeElectrons.length - 1; i >= 0; i--) {
      const e = activeElectrons[i];
      e.t += e.spd;
      if (e.t >= 1) {
        activeElectrons.splice(i, 1);
        continue;
      }
      electronPos[i*3]   = e.sx + (e.ex - e.sx) * e.t;
      electronPos[i*3+1] = e.sy + (e.ey - e.sy) * e.t;
      electronPos[i*3+2] = e.sz + (e.ez - e.sz) * e.t;
    }
    electronGeo.setDrawRange(0, activeElectrons.length);
    (electronGeo.attributes["position"] as THREE.BufferAttribute).needsUpdate = true;
    electronMat.opacity = curElectrons;

    // Camera orbit
    camera.position.x = Math.sin(t * 0.02) * 5;
    camera.position.y = Math.cos(t * 0.03) * 3;
    camera.lookAt(0, 0, cloudZ * 0.2);

    renderer.render(scene, camera);
  }

  animate();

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
}
