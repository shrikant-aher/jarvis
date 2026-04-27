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
