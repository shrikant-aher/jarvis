// settings.ts — Slide-in settings panel for JARVIS

const panel    = document.getElementById("settings-panel")!;
const overlay  = document.getElementById("settings-overlay")!;
const closeBtn = document.getElementById("settings-close")!;
const body     = document.getElementById("settings-body")!;

let loaded = false;

// ── Open / Close ──────────────────────────────────────────────────────────────

export function openSettings() {
  panel.classList.remove("settings-hidden");
  overlay.classList.remove("settings-hidden");
  if (!loaded) { loaded = true; renderSettings(); }
}

function closeSettings() {
  panel.classList.add("settings-hidden");
  overlay.classList.add("settings-hidden");
}

closeBtn.addEventListener("click", closeSettings);
overlay.addEventListener("click", closeSettings);

// ── Render ────────────────────────────────────────────────────────────────────

async function renderSettings() {
  body.innerHTML = `<div class="settings-loading">Loading…</div>`;
  const [status, prefs] = await Promise.all([
    fetch("/api/settings/status").then(r => r.json()).catch(() => ({})),
    fetch("/api/settings/preferences").then(r => r.json()).catch(() => ({})),
  ]);
  body.innerHTML = buildHTML(status, prefs);
  wireEvents(status, prefs);
}

function dot(ok: boolean) {
  return `<span class="status-dot ${ok ? "dot-green" : "dot-red"}"></span>`;
}

function buildHTML(status: Record<string,unknown>, prefs: Record<string,string>) {
  const savedLang = localStorage.getItem("jarvis_lang") ?? "en";
  const ambientOn = localStorage.getItem("jarvis_ambient") !== "off";
  const ambientVol = localStorage.getItem("jarvis_ambient_vol") ?? "0.08";
  return `
<section class="settings-section">
  <h3>API Keys</h3>
  ${keyRow("ANTHROPIC_API_KEY", "Anthropic",  "sk-ant-…", !!status.anthropic_key, true)}
  ${keyRow("GROQ_API_KEY",      "Groq",        "gsk_…",    !!status.groq_key,      false)}
  ${keyRow("ELEVENLABS_API_KEY","ElevenLabs",  "…",        !!status.elevenlabs_key,false)}
  ${keyRow("FISH_API_KEY",      "Fish Audio",  "…",        !!status.fish_key,      false)}
</section>
<section class="settings-section">
  <h3>Telegram</h3>
  ${keyRow("TELEGRAM_BOT_TOKEN","Bot Token", "…",  false, false)}
  ${keyRow("TELEGRAM_CHAT_ID",  "Chat ID",   "…",  false, false)}
</section>
<section class="settings-section">
  <h3>Connection Status</h3>
  <div class="status-grid">
    <div>${dot(!!status.anthropic_key)} Claude API</div>
    <div>${dot(!!status.groq_key)} Groq STT</div>
    <div>${dot(!!status.elevenlabs_key)} ElevenLabs TTS</div>
    <div>${dot(!!status.telegram_configured)} Telegram</div>
  </div>
</section>
<section class="settings-section">
  <h3>Preferences</h3>
  <label class="settings-label">Your name
    <input class="settings-input" id="pref-name" type="text" value="${escHtml(prefs.user_name || "")}" placeholder="sir"/>
  </label>
  <label class="settings-label">Calendar accounts (comma-separated)
    <input class="settings-input" id="pref-calendars" type="text" value="${escHtml(prefs.calendar_accounts || "")}" placeholder="you@gmail.com"/>
  </label>
  <button class="settings-btn" id="btn-save-prefs">Save Preferences</button>
  <span id="prefs-saved" style="display:none;color:var(--accent);margin-left:8px">✓ Saved</span>
</section>
<section class="settings-section">
  <h3>Language & Ambient</h3>
  <label class="settings-label">STT Language
    <select class="settings-input" id="stt-language">
      <option value="en" ${savedLang === "en" ? "selected" : ""}>English</option>
      <option value="cs" ${savedLang === "cs" ? "selected" : ""}>Czech (česky)</option>
      <option value="de" ${savedLang === "de" ? "selected" : ""}>German</option>
      <option value="fr" ${savedLang === "fr" ? "selected" : ""}>French</option>
      <option value="es" ${savedLang === "es" ? "selected" : ""}>Spanish</option>
      <option value="auto" ${savedLang === "auto" ? "selected" : ""}>Auto-detect</option>
    </select>
  </label>
  <button class="settings-btn" id="btn-set-language" style="margin-bottom:12px">Apply Language</button>
  <label class="settings-label" style="flex-direction:row;align-items:center;gap:10px">
    <input type="checkbox" id="ambient-toggle" ${ambientOn ? "checked" : ""}/>
    Enable ambient audio
  </label>
  <label class="settings-label">Volume
    <input type="range" id="ambient-vol" min="0" max="1" step="0.01" value="${ambientVol}" style="accent-color:var(--accent)"/>
  </label>
</section>
<section class="settings-section">
  <h3>System Info</h3>
  <div class="settings-info">Server port: ${status.server_port ?? 8340}</div>
</section>
`;
}

function keyRow(envKey: string, label: string, placeholder: string, configured: boolean, showTest: boolean) {
  const testBtn = showTest
    ? `<button class="settings-btn-sm" data-test="${envKey}">Test</button>`
    : "";
  const status = configured
    ? `<span class="key-configured">✓ configured</span>`
    : `<span class="key-missing">not set</span>`;
  return `
<div class="key-row" data-env="${envKey}">
  <div class="key-label">${label} ${status}</div>
  <div class="key-input-row">
    <input class="settings-input key-input" type="password" placeholder="${placeholder}" autocomplete="off"/>
    <button class="settings-btn-sm" data-save="${envKey}">Save</button>
    ${testBtn}
  </div>
  <div class="key-feedback" id="fb-${envKey}"></div>
</div>`;
}

function escHtml(s: string) {
  return s.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
}

// ── Events ────────────────────────────────────────────────────────────────────

function wireEvents(_status: Record<string,unknown>, _prefs: Record<string,string>) {
  // Save API key buttons
  body.querySelectorAll<HTMLButtonElement>("[data-save]").forEach(btn => {
    btn.addEventListener("click", async () => {
      const envKey = btn.dataset.save!;
      const row = body.querySelector<HTMLElement>(`[data-env="${envKey}"]`)!;
      const input = row.querySelector<HTMLInputElement>(".key-input")!;
      const fb = document.getElementById(`fb-${envKey}`)!;
      const val = input.value.trim();
      if (!val) { fb.textContent = "Enter a value first."; return; }
      const res = await fetch("/api/settings/keys", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({ key_name: envKey, key_value: val }),
      }).then(r => r.json()).catch(() => ({ok: false}));
      fb.textContent = res.ok ? "✓ Saved — restart server to apply" : "✗ Failed";
      input.value = "";
    });
  });

  // Test buttons (Anthropic and Fish)
  body.querySelectorAll<HTMLButtonElement>("[data-test]").forEach(btn => {
    btn.addEventListener("click", async () => {
      const envKey = btn.dataset.test!;
      const row = body.querySelector<HTMLElement>(`[data-env="${envKey}"]`)!;
      const input = row.querySelector<HTMLInputElement>(".key-input")!;
      const fb = document.getElementById(`fb-${envKey}`)!;
      const key = input.value.trim();
      if (!key) { fb.textContent = "Enter key first."; return; }
      fb.textContent = "Testing…";
      const endpoint = envKey === "ANTHROPIC_API_KEY"
        ? "/api/settings/test-anthropic"
        : "/api/settings/test-fish";
      const res = await fetch(endpoint, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({ key }),
      }).then(r => r.json()).catch(() => ({ok: false}));
      fb.textContent = res.ok ? "✓ Key works!" : `✗ ${res.error ?? "Failed"}`;
    });
  });

  // Save preferences
  document.getElementById("btn-save-prefs")?.addEventListener("click", async () => {
    const name = (document.getElementById("pref-name") as HTMLInputElement).value.trim();
    const calendars = (document.getElementById("pref-calendars") as HTMLInputElement).value.trim();
    await fetch("/api/settings/preferences", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({ user_name: name, calendar_accounts: calendars }),
    });
    const saved = document.getElementById("prefs-saved")!;
    saved.style.display = "inline";
    setTimeout(() => { saved.style.display = "none"; }, 2000);
  });

  // Language picker
  document.getElementById("btn-set-language")?.addEventListener("click", () => {
    const sel = (document.getElementById("stt-language") as HTMLSelectElement).value;
    localStorage.setItem("jarvis_lang", sel);
  });

  // Ambient toggle + volume
  document.getElementById("ambient-toggle")?.addEventListener("change", (e) => {
    const on = (e.target as HTMLInputElement).checked;
    localStorage.setItem("jarvis_ambient", on ? "on" : "off");
  });
  document.getElementById("ambient-vol")?.addEventListener("input", (e) => {
    const vol = (e.target as HTMLInputElement).value;
    localStorage.setItem("jarvis_ambient_vol", vol);
    if ((window as any)._jarvisAmbient) {
      (window as any)._jarvisAmbient.volume = parseFloat(vol);
    }
  });
}

// ── First-time wizard ─────────────────────────────────────────────────────────

export async function checkFirstTimeSetup() {
  try {
    const status = await fetch("/api/settings/status").then(r => r.json());
    if (!status.anthropic_key) {
      openSettings();
    }
  } catch {
    // Server not ready yet — skip
  }
}
