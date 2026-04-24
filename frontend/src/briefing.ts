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

export function hideBriefingCard(): void {
  if (dismissTimer) { clearTimeout(dismissTimer); dismissTimer = null; }
  document.getElementById("briefing-card")?.classList.add("briefing-hidden");
}

function esc(s: string): string {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}
