import type { OrbState } from "./orb";

export interface Hud {
  setState(state: OrbState): void;
  setTranscript(text: string): void;
  setPersona(name: string): void;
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

  makeLabel("hud-label-tl", "SYS", `ONLINE<span class="hud-cursor">_</span>`);
  makeLabel("hud-label-tr", "V4.6", "READY");
  const stateVal   = makeLabel("hud-label-bl", "STATE",  "idle");
  const personaVal = makeLabel("hud-label-br", "AI", "J.A.R.V.I.S.");

  // ── Clock (top center) ────────────────────────────────────────────────────
  const clockEl = document.createElement("div");
  clockEl.className = "hud-clock";
  overlay.appendChild(clockEl);

  function updateClock() {
    const now = new Date();
    const hh = String(now.getHours()).padStart(2, "0");
    const mm = String(now.getMinutes()).padStart(2, "0");
    const ss = String(now.getSeconds()).padStart(2, "0");
    clockEl.textContent = `${hh}:${mm}:${ss}`;
  }
  updateClock();
  const clockTimer = setInterval(updateClock, 1000);

  // ── Battery (bottom-left extra row) ──────────────────────────────────────
  const battWrap = document.createElement("div");
  battWrap.className = "hud-batt";
  overlay.appendChild(battWrap);
  const battLabel = document.createElement("span");
  battLabel.className = "hud-batt-label";
  battLabel.textContent = "PWR";
  const battVal = document.createElement("span");
  battVal.className = "hud-batt-val";
  battVal.textContent = "---%";
  const battBar = document.createElement("div");
  battBar.className = "hud-battbar";
  const battFill = document.createElement("div");
  battFill.className = "hud-battbar-fill";
  battBar.appendChild(battFill);
  battWrap.appendChild(battLabel);
  battWrap.appendChild(battVal);
  battWrap.appendChild(battBar);

  // ── CPU (bottom-right extra row) ──────────────────────────────────────────
  const cpuWrap = document.createElement("div");
  cpuWrap.className = "hud-cpu";
  overlay.appendChild(cpuWrap);
  const cpuLabel = document.createElement("span");
  cpuLabel.className = "hud-cpu-label";
  cpuLabel.textContent = "CPU";
  const cpuVal = document.createElement("span");
  cpuVal.className = "hud-cpu-val";
  cpuVal.textContent = "--%";
  cpuWrap.appendChild(cpuLabel);
  cpuWrap.appendChild(cpuVal);

  // ── STARK INDUSTRIES (bottom center) ─────────────────────────────────────
  const starkEl = document.createElement("div");
  starkEl.className = "hud-stark";
  starkEl.textContent = "STARK INDUSTRIES";
  overlay.appendChild(starkEl);

  // ── Transcript display (center bottom) ───────────────────────────────────
  const transcriptEl = document.createElement("div");
  transcriptEl.className = "hud-transcript";
  overlay.appendChild(transcriptEl);
  let transcriptTimer: ReturnType<typeof setTimeout> | null = null;

  // ── System stats polling ──────────────────────────────────────────────────
  async function pollSystem() {
    try {
      const base = ("__TAURI_INTERNALS__" in window || "__TAURI__" in window)
        && window.location.port !== "5173"
        ? "http://localhost:8340" : "";
      const data = await fetch(`${base}/api/system`).then(r => r.json());
      if (data.battery != null) {
        const pct = data.battery as number;
        const ch  = data.charging as boolean;
        battVal.textContent = `${pct}%${ch ? "⚡" : ""}`;
        battFill.style.width = `${pct}%`;
        battFill.style.background = pct < 20
          ? "rgba(232,76,76,0.7)"
          : ch ? "rgba(76,232,150,0.7)"
               : "rgba(76,168,232,0.7)";
      }
      if (data.cpu != null) {
        cpuVal.textContent = `${(data.cpu as number).toFixed(1)}%`;
      }
    } catch { /* offline */ }
  }
  pollSystem();
  const sysTimer = setInterval(pollSystem, 15_000);

  // ── State ─────────────────────────────────────────────────────────────────
  function setState(state: OrbState) {
    stateVal.textContent = state;
    const isActive = state !== "idle";
    brackets.forEach(b => b.classList.toggle("hud-bracket-active", isActive));
  }

  function setTranscript(text: string) {
    if (transcriptTimer) clearTimeout(transcriptTimer);
    transcriptEl.textContent = `"${text}"`;
    transcriptEl.classList.add("hud-transcript-visible");
    transcriptTimer = setTimeout(() => {
      transcriptEl.classList.remove("hud-transcript-visible");
    }, 6000);
  }

  function setPersona(name: string) {
    personaVal.textContent = name === "FRIDAY" ? "F.R.I.D.A.Y." : "J.A.R.V.I.S.";
    overlay.classList.toggle("hud-friday", name === "FRIDAY");
  }

  return {
    setState,
    setTranscript,
    setPersona,
    dispose() {
      clearInterval(clockTimer);
      clearInterval(sysTimer);
      overlay.remove();
    },
  };
}
