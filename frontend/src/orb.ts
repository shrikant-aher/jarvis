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

  // ── Radar sweep (thinking state) ──────────────────────────────────────────
  const radarUniforms = {
    uSweepAngle: { value: 0.0 },
    uOpacity:    { value: 0.0 },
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
