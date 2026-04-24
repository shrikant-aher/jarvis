interface MarketTicker {
  name: string;
  change_pct: number;
  arrow: string;
  positive: boolean;
}

interface BriefingData {
  date?: string;
  time?: string;
  weather?: string;
  market?: MarketTicker[];
  news?: string[];
}

const DISMISS_MS = 20_000;

let dismissTimer: ReturnType<typeof setTimeout> | null = null;

export function initBriefing(): void {
  const closeBtn = document.getElementById("briefing-close");
  closeBtn?.addEventListener("click", hideBriefingCard);
}

export function showBriefingCard(data: BriefingData): void {
  const card = document.getElementById("briefing-card");
  if (!card) return;

  const dateEl    = document.getElementById("briefing-date");
  const timeEl    = document.getElementById("briefing-time");
  const weatherEl = document.getElementById("briefing-weather");
  const tickersEl = document.getElementById("briefing-tickers");
  const newsEl    = document.getElementById("briefing-news");

  if (dateEl)    dateEl.textContent    = data.date ?? "";
  if (timeEl)    timeEl.textContent    = data.time ?? "";
  if (weatherEl) weatherEl.textContent = data.weather ?? "";

  if (tickersEl) {
    tickersEl.innerHTML = "";
    for (const t of (data.market ?? [])) {
      const div = document.createElement("div");
      div.className = "briefing-ticker";
      const cls = t.positive ? "up" : "dn";
      div.innerHTML =
        `<div class="briefing-ticker-name">${esc(t.name)}</div>` +
        `<div class="briefing-ticker-val ${cls}">${t.arrow} ${Math.abs(t.change_pct).toFixed(2)}%</div>`;
      tickersEl.appendChild(div);
    }
  }

  if (newsEl) {
    newsEl.innerHTML = "";
    const headline = (data.news ?? [])[0];
    if (headline) {
      newsEl.innerHTML =
        `<span class="briefing-news-dot"></span><span>${esc(headline)}</span>`;
    }
  }

  card.classList.remove("briefing-hidden");

  if (dismissTimer) clearTimeout(dismissTimer);
  dismissTimer = setTimeout(hideBriefingCard, DISMISS_MS);
}

const SYSTEM_LABELS: Record<string, string> = {
  weather:  "Weather",
  market:   "Markets",
  calendar: "Calendar",
  email:    "Email",
  system:   "System",
};

export function showBootCard(systems: string[]): void {
  const card = document.getElementById("briefing-card");
  if (!card) return;

  const dateEl    = document.getElementById("briefing-date");
  const timeEl    = document.getElementById("briefing-time");
  const weatherEl = document.getElementById("briefing-weather");
  const tickersEl = document.getElementById("briefing-tickers");
  const newsEl    = document.getElementById("briefing-news");

  const now = new Date();
  if (dateEl) dateEl.textContent = now.toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric" });
  if (timeEl) timeEl.textContent = now.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });
  if (weatherEl) weatherEl.textContent = "";
  if (newsEl) newsEl.innerHTML = "";

  if (tickersEl) {
    tickersEl.innerHTML = "";
    tickersEl.style.flexDirection = "column";
    tickersEl.style.gap = "0";
    tickersEl.style.borderBottom = "none";
    for (const sys of systems) {
      const row = document.createElement("div");
      row.className = "boot-row";
      row.id = `boot-row-${sys}`;
      row.innerHTML =
        `<span class="boot-icon pending" id="boot-icon-${sys}">⟳</span>` +
        `<span class="boot-detail" id="boot-detail-${sys}">${esc(SYSTEM_LABELS[sys] ?? sys)}</span>`;
      tickersEl.appendChild(row);
    }
  }

  card.classList.remove("briefing-hidden");
  if (dismissTimer) { clearTimeout(dismissTimer); dismissTimer = null; }
  dismissTimer = setTimeout(hideBriefingCard, 30_000);
}

export function updateBootRow(system: string, status: "ok" | "error", detail: string): void {
  const icon     = document.getElementById(`boot-icon-${system}`);
  const detailEl = document.getElementById(`boot-detail-${system}`);
  if (!icon || !detailEl) return;

  icon.classList.remove("pending");
  if (status === "ok") {
    icon.classList.add("ok");
    icon.textContent = "✓";
    detailEl.textContent = detail;
  } else {
    icon.classList.add("error");
    icon.textContent = "⚠";
    detailEl.textContent = "unavailable";
  }
}

export function hideBriefingCard(): void {
  if (dismissTimer) { clearTimeout(dismissTimer); dismissTimer = null; }
  document.getElementById("briefing-card")?.classList.add("briefing-hidden");
}

function esc(s: string): string {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}
