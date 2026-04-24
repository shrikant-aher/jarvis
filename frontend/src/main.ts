import { createOrb, type OrbState } from "./orb";
import { createSocket } from "./ws";
import { createVoiceInput, createAudioPlayer } from "./voice";
import { openSettings, checkFirstTimeSetup } from "./settings";
import { initDashboard, updateAgents, addAgentFromTask, completeAgent, type Agent } from "./dashboard";
import { openWebView, closeWebView } from "./webview";
import { initBriefing, showBriefingCard, hideBriefingCard } from "./briefing";

type AppState = "idle" | "listening" | "thinking" | "speaking";

const canvas      = document.getElementById("orb-canvas")  as HTMLCanvasElement;
const statusEl    = document.getElementById("status-text") as HTMLDivElement;
const errorEl     = document.getElementById("error-text")  as HTMLDivElement;
const btnMute     = document.getElementById("btn-mute")    as HTMLButtonElement;
const btnMenu     = document.getElementById("btn-menu")    as HTMLButtonElement;
const menuDrop    = document.getElementById("menu-dropdown") as HTMLDivElement;
const btnSettings = document.getElementById("btn-settings") as HTMLButtonElement;
const btnRestart  = document.getElementById("btn-restart") as HTMLButtonElement;
const btnFixSelf  = document.getElementById("btn-fix-self") as HTMLButtonElement;

const orb         = createOrb(canvas);
const _wsProto    = window.location.protocol === "https:" ? "wss:" : "ws:";
const socket      = createSocket(`${_wsProto}//${window.location.host}/ws/voice`);
const audioPlayer = createAudioPlayer();
const voiceInput  = createVoiceInput();
initDashboard();
initBriefing();

let appState: AppState = "idle";
let isMuted = false;
let hasEverConnected = false;
let idleTimer: ReturnType<typeof setTimeout> | null = null;

// ── State machine ─────────────────────────────────────────────────────────────

function transition(next: AppState) {
  if (appState === next) return;
  appState = next;

  if (idleTimer) { clearTimeout(idleTimer); idleTimer = null; }

  const orbMap: Record<AppState, OrbState> = {
    idle: "idle", listening: "listening", thinking: "thinking", speaking: "speaking",
  };
  orb.setState(orbMap[next]);

  const labels: Record<AppState, string> = {
    idle: "", listening: "listening", thinking: "thinking...", speaking: "",
  };
  statusEl.textContent = labels[next];

  switch (next) {
    case "idle":
      // 500ms delay before resuming mic — lets audio dissipate so we don't echo
      idleTimer = setTimeout(() => {
        if (!isMuted) voiceInput.resume();
      }, 500);
      break;
    case "listening":
      if (!isMuted) voiceInput.resume();
      break;
    case "thinking":
    case "speaking":
      voiceInput.pause();
      break;
  }
}

// ── Audio player callbacks ────────────────────────────────────────────────────

audioPlayer.onFinished(() => transition("idle"));

// ── Voice input ───────────────────────────────────────────────────────────────

voiceInput.onTranscript((text) => {
  audioPlayer.stop();
  hideBriefingCard();
  closeWebView().catch(() => {});
  socket.send({ type: "transcript", text, isFinal: true });
  transition("thinking");
});

voiceInput.onError((msg) => showError(msg));

// ── WebSocket messages ────────────────────────────────────────────────────────

socket.onMessage((msg) => {
  if (msg.type === "audio") {
    if (msg.data) {
      transition("speaking");
      audioPlayer.enqueue(msg.data as string);
      if (msg.text) statusEl.textContent = msg.text as string;
    } else {
      transition("idle");
    }
  } else if (msg.type === "status") {
    const state = msg.state as string;
    if (state === "thinking" || state === "working") {
      transition("thinking");
      if (state === "working") statusEl.textContent = "working...";
    } else if (state === "idle") {
      if (appState !== "speaking") transition("idle");
    }
  } else if (msg.type === "tts_fallback") {
    showToast(msg.message as string, 4000);
  } else if (msg.type === "task_spawned") {
    addAgentFromTask(msg.task_id as string, msg.prompt as string);
    showToast(`→ ${(msg.prompt as string).slice(0, 40)}`, 2000);
  } else if (msg.type === "task_complete") {
    completeAgent(msg.task_id as string ?? "", msg.name as string ?? "");
    showToast(`✓ ${msg.name} done`, 3000);
  } else if (msg.type === "agent_status") {
    updateAgents(msg.agents as Agent[]);
  } else if (msg.type === "open_webview") {
    openWebView(msg.url as string).catch(() => {});
  } else if (msg.type === "briefing_card") {
    showBriefingCard(msg as any);
  } else if (msg.type === "action_queued") {
    showToast(`→ ${msg.action}`, 2000);
  }
});

// ── Connection ────────────────────────────────────────────────────────────────

socket.onConnectionChange((connected) => {
  if (connected) {
    const isFirstConnect = !hasEverConnected;
    if (hasEverConnected) showToast("✓ reconnected", 2000);
    hasEverConnected = true;
    if (!isMuted) voiceInput.start();
    transition("listening");
    if (isFirstConnect) startAmbient();
  } else if (hasEverConnected) {
    statusEl.textContent = "reconnecting to JARVIS...";
    voiceInput.pause();
    transition("idle");
  }
});

// ── Controls ──────────────────────────────────────────────────────────────────

btnMute.addEventListener("click", () => {
  isMuted = !isMuted;
  btnMute.classList.toggle("muted", isMuted);
  if (isMuted) {
    voiceInput.pause();
  } else {
    voiceInput.resume();
  }
});

btnMenu.addEventListener("click", (e) => {
  e.stopPropagation();
  menuDrop.style.display = menuDrop.style.display === "none" ? "block" : "none";
});

document.addEventListener("click", () => {
  menuDrop.style.display = "none";
});

btnSettings.addEventListener("click", () => {
  menuDrop.style.display = "none";
  openSettings();
});

btnRestart.addEventListener("click", async () => {
  menuDrop.style.display = "none";
  await fetch("/api/restart", { method: "POST" });
  showToast("restarting...", 4000);
  setTimeout(() => window.location.reload(), 4000);
});

btnFixSelf.addEventListener("click", () => {
  menuDrop.style.display = "none";
  socket.send({ type: "fix_self" });
});

// ── Utilities ─────────────────────────────────────────────────────────────────

function showError(msg: string) {
  errorEl.textContent = msg;
  errorEl.classList.add("visible");
  setTimeout(() => errorEl.classList.remove("visible"), 5000);
}

let activeToast: HTMLDivElement | null = null;

function showToast(msg: string, durationMs: number) {
  activeToast?.remove();
  const el = document.createElement("div");
  el.className = "jarvis-toast";
  el.textContent = msg;
  document.body.appendChild(el);
  requestAnimationFrame(() => el.classList.add("visible"));
  activeToast = el;
  setTimeout(() => {
    el.classList.remove("visible");
    setTimeout(() => el.remove(), 300);
    if (activeToast === el) activeToast = null;
  }, durationMs);
}

// ── Startup ───────────────────────────────────────────────────────────────────

// Connect analyser to orb
orb.setAnalyser(audioPlayer.getAnalyser());

// Ensure audio context is unlocked
audioPlayer.ensureUnlocked();

// Auto-unlock on any interaction
["click", "keydown", "touchstart"].forEach((ev) =>
  document.addEventListener(ev, () => audioPlayer.ensureUnlocked(), { once: true })
);

// ── Ambient audio ─────────────────────────────────────────────────────────────

let ambientAudio: HTMLAudioElement | null = null;

async function startAmbient() {
  if (localStorage.getItem("jarvis_ambient") === "off") return;
  try {
    const data = await fetch("/api/ambient/list").then(r => r.json());
    if (!data.files || data.files.length === 0) return;
    const files: string[] = data.files;
    const file = files[Math.floor(Math.random() * files.length)];
    ambientAudio = new Audio(`/api/ambient/${encodeURIComponent(file)}`);
    ambientAudio.loop = true;
    const vol = parseFloat(localStorage.getItem("jarvis_ambient_vol") ?? "0.08");
    ambientAudio.volume = Math.min(1, Math.max(0, vol));
    ambientAudio.play().catch(() => {});  // silently fail if autoplay blocked
  } catch { /* ambient dir not configured */ }
}

setTimeout(checkFirstTimeSetup, 2000);

// ── Tauri window controls ─────────────────────────────────────────────────────

if ("__TAURI_INTERNALS__" in window || "__TAURI__" in window) {
  const wcEl = document.getElementById("window-controls");
  if (wcEl) wcEl.classList.add("visible");

  import("@tauri-apps/api/window").then(({ getCurrentWindow }) => {
    const win = getCurrentWindow();
    document.getElementById("btn-wc-close")   ?.addEventListener("click", () => win.close());
    document.getElementById("btn-wc-minimize")?.addEventListener("click", () => win.minimize());
    document.getElementById("btn-wc-maximize")?.addEventListener("click", () => win.toggleMaximize());
  }).catch(() => {/* not in Tauri */});
}
