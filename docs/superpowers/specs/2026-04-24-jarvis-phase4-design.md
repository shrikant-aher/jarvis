# JARVIS Phase 4 Design — ADO Integration, Tauri App, Agent Dashboard, WebView Panel

**Date:** 2026-04-24  
**Status:** Approved  
**Builds on:** Phase 3 (Computer Use, wake endpoint, ambient audio, multi-language STT)

---

## Overview

Four capabilities added to JARVIS in Phase 4:

1. **Tauri native app** — wraps existing Vite frontend into `JARVIS.app` (Dock-launchable, no browser needed)
2. **Azure DevOps integration** — full two-way: read PRs/work items, create/update items, trigger pipelines, linked codebase workflow
3. **Task dashboard UI panel** — live agent status panel (running/queued/completed) slides up from bottom
4. **WebView panel** — second native Tauri window slides in from right when JARVIS opens a URL

---

## Architecture

```
JARVIS (Phase 4)
├── frontend/
│   ├── src/                    ← unchanged (orb, voice, WebSocket, settings)
│   │   └── dashboard.ts        ← NEW: task dashboard panel logic
│   └── src-tauri/              ← NEW: Tauri shell
│       ├── tauri.conf.json
│       ├── Cargo.toml
│       └── src/main.rs
├── ado.py                      ← NEW: Azure DevOps REST client
├── server.py                   ← extended: ADO action tags, codebase workflow, agent_status messages
└── .env                        ← 4 new vars
```

**New environment variables:**
```
ADO_ORG=your-org
ADO_PROJECT=your-project
ADO_PAT=your-personal-access-token
CODEBASE_DIR=/Users/shrikant.aher/codebase
```

---

## Section 1: Tauri Native App

### Setup

`frontend/src-tauri/` contains:
- `Cargo.toml` — tauri + tauri-plugin-shell dependencies
- `tauri.conf.json` — window config, permissions, bundle identifier
- `src/main.rs` — 10-line Tauri boilerplate

### Window config
- Size: 900×700, resizable
- Frameless (no OS title bar), draggable via orb area
- Background: `#050508` (matches existing CSS)
- Bundle ID: `com.jarvis.app`
- App name: `JARVIS`

### Scripts added to `frontend/package.json`
```json
"tauri": "tauri",
"tauri:dev": "tauri dev",
"tauri:build": "tauri build"
```

- Dev: `npm run tauri:dev` → native window wrapping `localhost:5173`
- Build: `npm run tauri:build` → `JARVIS.app` in `src-tauri/target/release/bundle/macos/`

### Permissions required
- `shell:execute` — for spawning Claude Code, git commands
- `http:fetch` — for ADO REST API calls via backend
- `fs:read` — codebase folder scanning

---

## Section 2: WebView Panel

### Behaviour
When JARVIS mentions a URL (BROWSE, RESEARCH, ADO PR link), a second native Tauri window opens positioned to the right of the main JARVIS window.

### Layout
```
┌─────────────────┬──────────────────────────┐
│                 │  [url bar]          [✕]  │
│   JARVIS orb   │                           │
│                 │   <live website here>     │
│   (main app)   │                           │
│                 │                           │
└─────────────────┴──────────────────────────┘
```

### Implementation
- `frontend/src/webview.ts` — new module
- `openWebView(url: string)` — creates a `WebviewWindow` via Tauri API, positioned right of main window, width 800px, full height
- Minimal chrome: URL bar (read-only, shows current URL) + close button, styled dark to match JARVIS theme
- Triggered by WebSocket message `{type: "open_webview", url: "..."}` from server
- Closes on: close button click, voice command "close", or new voice command starts
- Server sends `open_webview` message whenever it dispatches `BROWSE` or `RESEARCH` actions

---

## Section 3: Task Dashboard UI Panel

### Layout (slides up from bottom of main window)
```
┌─────────────────────────────────────────────┐
│  JARVIS orb + status text                   │
├─────────────────────────────────────────────┤
│ ▲ AGENTS                            [hide] │
│ ● Claude Code — JioNews   running    2m    │
│ ✓ ADO: fetch PR #42       done       0s    │
│ ○ Groq Whisper            pending          │
└─────────────────────────────────────────────┘
```

### Agent row
- Colored dot: cyan pulse = running, green = done, red = failed, grey = pending
- Columns: agent name, status label, elapsed time
- Click row → expands inline to show last 10 lines of stdout

### Toggle
- New `[≡]` button added to `#controls` top-right
- Slides panel up/down with CSS transition (300ms ease)

### Active agent label (always visible, below orb)
```
JARVIS
Claude Code — JioNews ●
```
- Replaces static "JARVIS" label when any agent is active
- Fades back to "JARVIS" when all agents complete

### Implementation
- `frontend/src/dashboard.ts` — new module, manages panel state and DOM
- Fed by existing WebSocket `task_spawned`, `task_complete` messages + new `agent_status` message
- New WebSocket message from server:
```json
{
  "type": "agent_status",
  "agents": [
    {"id": "abc123", "name": "Claude Code — JioNews", "status": "running", "elapsed": 120, "output": "last 10 lines..."},
    {"id": "def456", "name": "ADO: fetch PR #42", "status": "done", "elapsed": 1}
  ]
}
```
- Server broadcasts `agent_status` every 2 seconds when any agent is active

---

## Section 4: ADO Integration (`ado.py`)

### Auth
Personal Access Token (PAT) passed as `Authorization: Basic base64(:PAT)` header on all requests.  
Base URL: `https://dev.azure.com/{ADO_ORG}/{ADO_PROJECT}/_apis/`

### Data models
```python
@dataclass
class WorkItem:
    id: int
    title: str
    type: str        # "Bug", "Task", "User Story"
    state: str       # "Active", "New", "Resolved"
    assigned_to: str
    description: str
    repo: str        # linked repository name

@dataclass
class PR:
    id: int
    title: str
    status: str
    source_branch: str
    target_branch: str
    repo: str
    url: str

@dataclass
class PipelineRun:
    id: int
    name: str
    status: str
    url: str
```

### Functions
```python
async def get_my_prs() -> list[PR]
async def get_work_item(id: int) -> WorkItem
async def get_my_work_items() -> list[WorkItem]
async def create_work_item(type: str, title: str, description: str) -> WorkItem
async def update_work_item(id: int, fields: dict) -> WorkItem
async def comment_on_pr(pr_id: int, comment: str) -> bool
async def trigger_pipeline(name: str, branch: str = "main") -> PipelineRun
async def work_on_item(item_id: int, codebase_dir: str) -> dict
```

All use `httpx.AsyncClient`. All gracefully return empty results (not raise) if ADO env vars are missing.

### `work_on_item` sequence
```
1. get_work_item(id) → fetch title, description, linked repo
2. fuzzy match repo name → folder in CODEBASE_DIR
3. git fetch origin in that folder
4. git checkout feature/{id}-{kebab-title} (create if not exists, push to origin)
5. update_work_item(id, {"state": "In Progress"})
6. spawn Claude Code session with work item as context prompt
7. return {branch, folder, task_id, work_item}
```

**Fuzzy matching:** lowercase both sides, strip punctuation, check if either contains the other. If no match found, JARVIS asks: "I couldn't find a local folder for JioNews. Which project should I use?"

### New action tags in `server.py`
```
[ACTION:ADO_GET_PRS]                          — list my PRs
[ACTION:ADO_GET_ITEM] item_id                 — fetch work item
[ACTION:ADO_MY_ITEMS]                         — list my work items
[ACTION:ADO_CREATE] type ||| title ||| desc   — create work item
[ACTION:ADO_UPDATE] id ||| field ||| value    — update work item field
[ACTION:ADO_COMMENT] pr_id ||| comment        — comment on PR
[ACTION:ADO_PIPELINE] name ||| branch         — trigger pipeline
[ACTION:ADO_WORK_ON] item_id                  — full linked workflow
```

### Fast action detection additions
Short-circuit for obvious ADO commands (no LLM needed):
- "my PRs" / "open PRs" / "pull requests" → `ADO_GET_PRS`
- "my work items" / "my tasks in ADO" → `ADO_MY_ITEMS`
- "work on task {number}" / "work on item {number}" → `ADO_WORK_ON {number}`
- "run the build" / "trigger pipeline" / "deploy" → `ADO_PIPELINE`

### System prompt additions
New capability lines added to JARVIS system prompt:
```
- Read Azure DevOps PRs, work items, pipeline status
- Create and update ADO work items by voice
- Trigger ADO pipelines by name
- Work on ADO task: checkout branch, open Claude Code with full context
- Know all projects in ~/codebase and ~/Desktop
```

---

## Section 5: Codebase Folder Integration

### `scan_projects()` extension
Current: scans `~/Desktop` for git repos.  
Phase 4: also scans `CODEBASE_DIR` (`/Users/shrikant.aher/codebase`). Both sets merged, deduplicated, available in system prompt as `known_projects`.

### Voice commands for codebase

| Say | Action |
|---|---|
| "What projects do I have?" | Lists CODEBASE_DIR + Desktop git repos |
| "Work on task 1234" | Full ADO workflow → branch → Claude Code |
| "Open JioNews in Claude" | Spawns Claude Code in matching folder, no ADO |
| "What branch am I on in JioNews?" | `git branch --show-current` in folder |
| "Commit my changes in JioNews" | `git add -A && git commit -m "<AI message>"` |

### Git operations
All git commands run via `asyncio.create_subprocess_exec` in the matched project folder, with 30s timeout. Output sent back as JARVIS voice response.

---

## Build & Run

### First-time Tauri setup
```bash
# Install Rust (one-time)
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh

# Install Tauri CLI
cargo install tauri-cli

# Install frontend deps
cd frontend && npm install

# Dev mode (native window)
npm run tauri:dev

# Production build
npm run tauri:build
# → frontend/src-tauri/target/release/bundle/macos/JARVIS.app
```

### Environment additions to `.env`
```
ADO_ORG=your-org
ADO_PROJECT=your-project
ADO_PAT=your-pat-token
CODEBASE_DIR=/Users/shrikant.aher/codebase
```

---

## Implementation Order

1. `ado.py` — ADO client module + new action tags in `server.py`
2. `frontend/src-tauri/` — Tauri scaffold + package.json scripts
3. `frontend/src/dashboard.ts` — task dashboard panel + agent label
4. `frontend/src/webview.ts` — WebView panel
5. `server.py` — `agent_status` broadcast, `open_webview` message, codebase scan extension
6. `.env.example` — document new vars
7. Test end-to-end: voice → ADO → branch → Claude Code → dashboard updates
