export interface Agent {
  id: string;
  name: string;
  status: "running" | "done" | "failed" | "pending";
  elapsed: number;
  output?: string;
}

let _agents: Agent[] = [];
let _visible = false;

const _panel   = () => document.getElementById("dashboard")!;
const _list    = () => document.getElementById("dashboard-list")!;
const _label   = () => document.getElementById("jarvis-label")!;
const _hideBtn = () => document.getElementById("btn-dashboard-hide")!;
const _showBtn = () => document.getElementById("btn-dashboard")!;

export function initDashboard(): void {
  _hideBtn().addEventListener("click", () => _setVisible(false));
  _showBtn().addEventListener("click", () => _setVisible(!_visible));
  (window as unknown as Record<string, unknown>)["_dashToggle"] = () => _setVisible(!_visible);
}

export function updateAgents(agents: Agent[]): void {
  _agents = agents;
  _render();
  _updateLabel();
  const hasActive = agents.some(a => a.status === "running" || a.status === "pending");
  if (hasActive && !_visible) _setVisible(true);
  if (agents.length === 0) _setVisible(false);
}

export function addAgentFromTask(taskId: string, name: string): void {
  if (_agents.find(a => a.id === taskId)) return;
  _agents.push({ id: taskId, name, status: "running", elapsed: 0 });
  _render();
  _updateLabel();
  if (!_visible) _setVisible(true);
}

export function completeAgent(taskId: string, name: string): void {
  const a = _agents.find(a => a.id === taskId || a.name === name);
  if (a) {
    a.status = "done";
  } else {
    _agents.push({ id: taskId, name, status: "done", elapsed: 0 });
  }
  _render();
  _updateLabel();
  // Auto-hide if all done after 3s
  if (_agents.every(a => a.status !== "running" && a.status !== "pending")) {
    setTimeout(() => {
      if (_agents.every(a => a.status !== "running" && a.status !== "pending")) {
        _setVisible(false);
        _agents = [];
      }
    }, 3000);
  }
}

function _setVisible(show: boolean): void {
  _visible = show;
  _panel().classList.toggle("dashboard-hidden", !show);
}

function _fmtElapsed(secs: number): string {
  if (secs < 60) return `${secs}s`;
  return `${Math.floor(secs / 60)}m`;
}

function _render(): void {
  const list = _list();
  list.innerHTML = "";
  for (const agent of _agents) {
    const row = document.createElement("div");
    row.className = "agent-row";
    row.dataset["id"] = agent.id;
    row.innerHTML = `
      <span class="agent-dot ${agent.status}"></span>
      <span class="agent-name">${_esc(agent.name)}</span>
      <span class="agent-status">${agent.status}</span>
      <span class="agent-elapsed">${agent.elapsed ? _fmtElapsed(agent.elapsed) : ""}</span>
    `.trim();

    if (agent.output) {
      const out = document.createElement("div");
      out.className = "agent-output";
      out.textContent = agent.output;
      row.addEventListener("click", () => {
        row.classList.toggle("expanded");
      });
      list.appendChild(row);
      list.appendChild(out);
    } else {
      list.appendChild(row);
    }
  }
}

function _updateLabel(): void {
  const running = _agents.filter(a => a.status === "running");
  const lbl = _label();
  if (running.length > 0) {
    lbl.textContent = `${running[0].name} ●`;
    lbl.style.color = "rgba(14, 165, 233, 0.5)";
  } else {
    lbl.textContent = "JARVIS";
    lbl.style.color = "";
  }
}

function _esc(s: string): string {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}
