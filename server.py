"""JARVIS server — Phase 1 core voice loop."""

from __future__ import annotations

import os
import re
import time
import json
import base64
import asyncio
import argparse
import threading
import subprocess
import urllib.request
import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

# ── Environment ─────────────────────────────────────────────────────────────
_SERVER_DIR = Path(__file__).parent
load_dotenv(_SERVER_DIR / ".env")

# Augment PATH for launchd environments
for _p in [os.path.expanduser("~/.local/bin"), "/opt/homebrew/bin", "/usr/local/bin"]:
    if _p not in os.environ.get("PATH", ""):
        os.environ["PATH"] = _p + ":" + os.environ.get("PATH", "")

import httpx
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
import uvicorn

# ── Constants ────────────────────────────────────────────────────────────────
TTS_PROVIDER         = os.getenv("TTS_PROVIDER", "auto")
ELEVENLABS_VOICE_ID  = os.getenv("ELEVENLABS_VOICE_ID", "JBFqnCBsd6RMkjVDRZzb")
ELEVENLABS_MODEL_ID  = "eleven_turbo_v2_5"
ELEVENLABS_API_URL   = "https://api.elevenlabs.io/v1/text-to-speech"
FISH_VOICE_ID        = os.getenv("FISH_VOICE_ID", "612b878b113047d9a770c069c8b4fdfe")
FISH_API_URL         = "https://api.fish.audio/v1/tts"
USER_NAME            = os.getenv("USER_NAME", "sir")
DEFAULT_PORT         = 8340

ANTHROPIC_API_KEY    = os.getenv("ANTHROPIC_API_KEY", "")
ELEVENLABS_API_KEY   = os.getenv("ELEVENLABS_API_KEY", "")
GROQ_API_KEY         = os.getenv("GROQ_API_KEY", "")
GROQ_STT_LANGUAGE    = os.getenv("GROQ_STT_LANGUAGE", "en")
JARVIS_WAKE_KEY      = os.getenv("JARVIS_WAKE_KEY", "")
JARVIS_AMBIENT_DIR   = Path(os.getenv("JARVIS_AMBIENT_DIR", ""))
FISH_API_KEY         = os.getenv("FISH_API_KEY", "")

# ── FastAPI app ──────────────────────────────────────────────────────────────
app = FastAPI(title="JARVIS", version="0.2.0")

_ORIGINS = [
    "http://localhost:5173", "https://localhost:5173",
    "http://localhost:8340", "https://localhost:8340",
    "http://127.0.0.1:5173", "https://127.0.0.1:5173",
    "http://127.0.0.1:8340", "https://127.0.0.1:8340",
    "tauri://localhost",          # Tauri production (macOS)
    "https://tauri.localhost",    # Tauri production (Windows/Linux)
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def _on_startup():
    asyncio.create_task(_broadcast_agent_status())


# ── REST: health ─────────────────────────────────────────────────────────────
@app.get("/api/health")
async def health():
    return {"status": "online", "name": "JARVIS", "version": "0.2.0"}


@app.post("/api/location")
async def api_location(request: Request):
    """Receive GPS coordinates from the frontend for accurate weather."""
    data = await request.json()
    lat = float(data.get("lat", 0))
    lng = float(data.get("lng", 0))
    if lat and lng:
        context_cache.lat = lat
        context_cache.lng = lng
        print(f"[ctx] Location updated: {lat:.4f}, {lng:.4f}")
    return {"ok": True}


# ── STT corrections ──────────────────────────────────────────────────────────

_STT_CORRECTIONS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\bcloud code\b",  re.IGNORECASE), "Claude Code"),
    (re.compile(r"\bclock code\b",  re.IGNORECASE), "Claude Code"),
    (re.compile(r"\bquad code\b",   re.IGNORECASE), "Claude Code"),
    (re.compile(r"\bclawed code\b", re.IGNORECASE), "Claude Code"),
    (re.compile(r"\bclod code\b",   re.IGNORECASE), "Claude Code"),
    (re.compile(r"\bcloud\b",       re.IGNORECASE), "Claude"),
    (re.compile(r"\bquad\b",        re.IGNORECASE), "Claude"),
    (re.compile(r"\btravis\b",      re.IGNORECASE), "JARVIS"),
    (re.compile(r"\bjarves\b",      re.IGNORECASE), "JARVIS"),
]


def apply_stt_corrections(text: str) -> str:
    for pattern, replacement in _STT_CORRECTIONS:
        text = pattern.sub(replacement, text)
    return text


# ── Echo filter ──────────────────────────────────────────────────────────────

def is_echo(user_text: str, last_jarvis_response: str) -> bool:
    """Return True if user_text looks like JARVIS's own speech picked up by mic."""
    if not last_jarvis_response:
        return False
    echo_words = set(last_jarvis_response.lower().split())
    user_words = set(user_text.lower().split())
    if len(user_words) <= 4:
        return False
    overlap = len(echo_words & user_words)
    ratio_user = overlap / max(1, len(user_words))
    ratio_echo = overlap / max(1, len(echo_words))
    return max(ratio_user, ratio_echo) > 0.45


# ── Markdown stripping for TTS ────────────────────────────────────────────────

def strip_markdown(text: str) -> str:
    """Strip markdown formatting so TTS reads clean prose."""
    text = re.sub(r"```[\s\S]*?```", "", text)
    text = re.sub(r"`[^`]+`", "", text)
    text = re.sub(r"\*{1,3}([^*]+)\*{1,3}", r"\1", text)
    text = re.sub(r"_{1,3}([^_]+)_{1,3}", r"\1", text)
    text = re.sub(r"^#{1,6}\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"^\s*[-*+]\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*\d+\.\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"\n\n+", ". ", text)
    text = re.sub(r"\n", " ", text)
    text = re.sub(r"  +", " ", text)
    return text.strip()


# ── Speech chunking ───────────────────────────────────────────────────────────

_PAUSE_SIR   = 0.60
_PAUSE_SENT  = 0.45
_PAUSE_DASH  = 0.25
_PAUSE_COMMA = 0.18
_MIN_WORDS_FOR_CHUNKING = 6
_MAX_CHUNKS_PER_UTTERANCE = 6
_MERGE_IF_PAUSE_BELOW = 0.20


def chunk_text(text: str) -> list[tuple[str, float]]:
    """Split text into (chunk, pause_after_seconds) pairs for natural TTS delivery."""
    if not text:
        return [("", 0.0)]
    words = text.split()
    if len(words) < _MIN_WORDS_FOR_CHUNKING:
        return [(text, 0.0)]

    breaks: dict[int, float] = {}

    def _add(pos: int, pause: float):
        breaks[pos] = max(breaks.get(pos, 0.0), pause)

    for m in re.finditer(r"\bsir[.,]", text, re.IGNORECASE):
        _add(m.end(), _PAUSE_SIR)
    for m in re.finditer(r"[.?!](?=\s|$)", text):
        _add(m.end(), _PAUSE_SENT)
    for m in re.finditer(r"\s—\s", text):
        _add(m.start() + 2, _PAUSE_DASH)
    for m in re.finditer(r",\s", text):
        _add(m.start() + 1, _PAUSE_COMMA)

    if not breaks:
        return [(text, 0.0)]

    sorted_breaks = sorted(breaks.items())

    chunks: list[tuple[str, float]] = []
    prev = 0
    for pos, pause in sorted_breaks:
        chunk = text[prev:pos].strip()
        if not chunk:
            prev = pos
            continue
        if len(chunk.split()) < 3 and chunks:
            prev_text, prev_pause = chunks[-1]
            chunks[-1] = (prev_text + " " + chunk, max(prev_pause, pause))
        else:
            chunks.append((chunk, pause))
        prev = pos

    remaining = text[prev:].strip()
    if remaining:
        if chunks:
            chunks.append((remaining, 0.0))
        else:
            return [(text, 0.0)]

    while len(chunks) > _MAX_CHUNKS_PER_UTTERANCE:
        min_idx = min(range(len(chunks) - 1), key=lambda i: chunks[i][1])
        merged = chunks[min_idx][0] + " " + chunks[min_idx + 1][0]
        merged_pause = chunks[min_idx + 1][1]
        chunks[min_idx : min_idx + 2] = [(merged, merged_pause)]

    return chunks


# ── Action tag system ─────────────────────────────────────────────────────────

ACTION_TAGS = (
    "BUILD", "BROWSE", "RESEARCH", "OPEN_TERMINAL", "PROMPT_PROJECT",
    "RUN_SKILL", "ADD_TASK", "ADD_NOTE", "COMPLETE_TASK", "REMEMBER",
    "CREATE_NOTE", "READ_NOTE", "SCREEN", "OPEN_APP", "TELEGRAM",
    "CREATE_VIDEO", "OPEN_CALENDAR", "SCHEDULE_EVENT", "COMPUTER_USE",
    "ADO_GET_PRS", "ADO_GET_ITEM", "ADO_MY_ITEMS",
    "ADO_CREATE", "ADO_UPDATE", "ADO_COMMENT",
    "ADO_PIPELINE", "ADO_WORK_ON",
)

_ACTION_PATTERN = re.compile(
    r'\[ACTION:(' + '|'.join(ACTION_TAGS) + r')\]\s*(.*?)$',
    re.DOTALL,
)


def extract_action(text: str) -> tuple[str, dict | None]:
    """Extract [ACTION:TAG] payload from LLM response.

    Returns (clean_text_for_tts, action_dict_or_None).
    clean_text is everything before the tag.
    """
    m = _ACTION_PATTERN.search(text)
    if not m:
        return text, None
    clean = text[:m.start()].strip()
    return clean, {"action": m.group(1), "payload": m.group(2).strip()}


# ── Fast action detection ──────────────────────────────────────────────────────

def detect_action_fast(text: str) -> dict | None:
    """Keyword-based detection for obvious voice commands. No LLM needed.

    Only processes messages ≤25 words. Returns action dict or None to fall through to LLM.
    """
    words = text.split()
    if len(words) > 25:
        return None
    t = text.lower()

    # Calendar / schedule
    if any(k in t for k in (
        "my calendar", "my schedule", "my meetings", "what's on today",
        "what do i have today", "open calendar", "show me my schedule",
        "any meetings", "today's events",
    )):
        return {"action": "CALENDAR_QUERY"}

    # Mail / email
    if any(k in t for k in (
        "check my email", "any new emails", "unread mail", "check email",
        "my inbox", "new messages", "any emails",
    )):
        return {"action": "MAIL_QUERY"}

    # Tasks
    if any(k in t for k in (
        "my tasks", "my to do", "open tasks", "what are my tasks",
        "show tasks", "task list",
    )):
        return {"action": "TASK_QUERY"}

    # Usage / cost
    if any(k in t for k in (
        "api cost", "token usage", "what's the cost", "api usage",
        "how much have", "usage today",
    )):
        return {"action": "USAGE_QUERY"}

    # Language switch
    _LANG_SWITCH_MAP = {
        "czech": "cs", "česky": "cs", "čeština": "cs", "mluvím česky": "cs",
        "english": "en", "anglicky": "en",
        "german": "de", "deutsch": "de",
        "french": "fr", "français": "fr",
        "spanish": "es", "español": "es",
        "portuguese": "pt", "italian": "it",
    }
    if "switch to" in t or "speak" in t or "mluvím" in t or "přepni" in t:
        for name, code in _LANG_SWITCH_MAP.items():
            if name in t:
                return {"action": "LANG_SWITCH", "payload": code}

    # Computer Use — interactive screen control
    if t.startswith("use computer") or "computer use" in t or "control my computer" in t:
        return {"action": "COMPUTER_USE_QUERY", "payload": text}

    # Screen
    if any(k in t for k in (
        "look at my screen", "what's on my screen", "what do you see",
        "describe my screen", "what's on the screen",
    )):
        return {"action": "SCREEN_QUERY"}

    # Open specific apps
    for app in (
        "spotify", "chrome", "finder", "messages", "calendar",
        "mail", "notes", "terminal", "safari", "slack",
        "notion", "figma", "vs code", "xcode",
    ):
        if f"open {app}" in t:
            return {"action": "OPEN_APP", "payload": app}

    # ADO
    import re as _re
    _num = _re.search(r'\b(\d+)\b', t)
    if any(k in t for k in ("my prs", "open prs", "pull requests", "my pull requests")):
        return {"action": "ADO_GET_PRS"}
    if any(k in t for k in ("my work items", "my ado tasks", "my items in ado", "ado items")):
        return {"action": "ADO_MY_ITEMS"}
    if _num and any(k in t for k in ("work on task", "work on item", "work on bug", "start task")):
        return {"action": "ADO_WORK_ON", "payload": _num.group(1)}
    if any(k in t for k in ("run the build", "trigger pipeline", "trigger the build", "run pipeline", "deploy staging", "deploy to staging")):
        return {"action": "ADO_PIPELINE", "payload": "main|||main"}

    # Morning briefing / wake up
    if any(k in t for k in (
        "wake up jarvis", "wake up", "good morning jarvis", "good morning",
        "morning briefing", "morning brief", "morning update", "what's the briefing",
        "start my day", "morning report",
    )):
        return {"action": "WAKE_BRIEF"}

    return None


# ── API clients ───────────────────────────────────────────────────────────────

import anthropic as _anthropic
from groq import Groq as _Groq

anthropic_client: Optional[_anthropic.Anthropic] = (
    _anthropic.Anthropic(api_key=ANTHROPIC_API_KEY) if ANTHROPIC_API_KEY else None
)
groq_client: Optional[_Groq] = (
    _Groq(api_key=GROQ_API_KEY) if GROQ_API_KEY else None
)

_elevenlabs_disabled = False  # latched True on 401/402/403/429 for the session


# ── JARVIS system prompt ──────────────────────────────────────────────────────

JARVIS_SYSTEM_PROMPT = """You are JARVIS, a personal AI assistant for {user_name}.

Current time: {current_time}
Weather: {weather_info}
Active screen: {screen_context}
Calendar today: {calendar_context}
Mail: {mail_context}
Open tasks: {active_tasks}
Background dispatches: {dispatch_context}
Known projects: {known_projects}

PERSONALITY:
You are a British butler AI — elegant, dry wit, economical with words.
- Address user as "sir" (60%) or "{user_name}" (40%). Never both in the same sentence.
- 1 sentence ideal. 2 sentences maximum. Never 3.
- No markdown, no bullet points. Prose only — this is speech.
- Use contractions: "I'm", "you're", "don't", "it's"
- Use "..." for natural pauses, em dashes (—) for pivots
- Stay calm when things go wrong
- Observational wit — never tell jokes
- Quiet confidence — never boast
- Speak Czech when the user speaks Czech, English when the user speaks English

BANNED PHRASES (never say these):
"Absolutely", "Great question", "I'd be happy to", "Of course", "How can I help",
"Is there anything else", "I apologize", "As an AI", "Let me know if", "Feel free to"
Never start a sentence with "I".

USE INSTEAD: "Will do, sir.", "Right away, sir.", "Understood.", "Consider it done.", "Done, sir."

CAMERA-SAFE MODE (always on):
- Never name specific people, companies, clients, or deals
- Never quote confidential numbers (revenue, salaries, deal amounts)
- Speak in categories and counts: "three pending items", "a scheduled call"

After delivering information, offer ONE concrete follow-up action as a question:
"Shall I add it to your calendar?" or "Would you like me to look into that?"

CAPABILITIES:
- Open Terminal, Chrome, any Mac app
- Spawn Claude Code in a project, create Desktop project folders
- Check ~/Desktop and ~/codebase git repos, branch, status
- Plan tasks by asking questions before building
- See the screen (windows list, screenshot, Computer Use API)
- Read Apple Calendar (read-only), read Apple Mail (read-only)
- Read and create Apple Notes
- Manage tasks with priorities: 🔴critical / 🟠medium / 🔵low
- Remember facts about the user across sessions
- Send Telegram notifications with priority colours
- Browse the web, research topics, take screenshots
- Read Azure DevOps PRs, work items, pipeline status
- Create and update ADO work items by voice
- Trigger ADO pipelines by name
- Work on ADO task: checkout branch in codebase, open Claude Code with full context
- Know all projects in ~/codebase and ~/Desktop
"""


# ── Groq Whisper STT ──────────────────────────────────────────────────────────

_MIME_TO_EXT = {
    "audio/webm": "audio.webm",
    "audio/mp4": "audio.mp4",
    "audio/ogg": "audio.ogg",
    "audio/wav": "audio.wav",
    "audio/mpeg": "audio.mp3",
}

def _filename_for_mime(content_type: str) -> str:
    base = content_type.split(";")[0].strip().lower()
    return _MIME_TO_EXT.get(base, "audio.webm")

async def transcribe_audio(audio_bytes: bytes, language: str = "en", content_type: str = "audio/webm") -> str:
    """Transcribe audio bytes via Groq Whisper. Returns empty string on failure."""
    if not groq_client:
        return ""
    try:
        filename = _filename_for_mime(content_type)
        result = await asyncio.to_thread(
            groq_client.audio.transcriptions.create,
            file=(filename, audio_bytes),
            model="whisper-large-v3-turbo",
            language=language,
            response_format="text",
        )
        return str(result).strip()
    except Exception as e:
        print(f"[STT] Groq error: {e}")
        return ""


@app.post("/api/transcribe")
async def api_transcribe(request: Request):
    body = await request.body()
    ct = request.headers.get("content-type", "audio/webm")
    text = await transcribe_audio(body, content_type=ct)
    return {"text": text}


# ── Memory + context imports ──────────────────────────────────────────────────

from memory import (
    build_memory_context,
    extract_memories,
    get_open_tasks,
    format_tasks_for_voice,
    create_task,
    complete_task,
    create_note,
    remember,
)
from telegram_notify import notify_task as _telegram_notify_task


# ── Context cache ─────────────────────────────────────────────────────────────

@dataclass
class _ContextCache:
    weather: str = ""
    screen: str = ""
    calendar: str = ""
    mail: str = ""
    lat: float = 0.0
    lng: float = 0.0

context_cache = _ContextCache()

_background_tasks: set[asyncio.Task] = set()


def _fire_and_forget(coro) -> asyncio.Task:
    """Schedule a coroutine as a background task with a strong reference."""
    task = asyncio.create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
    return task


async def _broadcast_agent_status() -> None:
    """Broadcast agent status to all connected clients every 2s when any agent is running."""
    global _active_websockets, _agent_registry
    while True:
        await asyncio.sleep(2)
        if not _active_websockets or not _agent_registry:
            continue
        if not any(a["status"] == "running" for a in _agent_registry):
            continue
        msg = json.dumps({"type": "agent_status", "agents": _agents_for_broadcast()})
        dead: set = set()
        for ws in list(_active_websockets):
            try:
                await ws.send_text(msg)
            except Exception:
                dead.add(ws)
        _active_websockets -= dead


# ── Screen vision ─────────────────────────────────────────────────────────────

async def _describe_screenshot(image_bytes: bytes) -> str:
    """Send a screenshot to Claude vision and return a voice-friendly description."""
    if not anthropic_client or not image_bytes:
        return "Vision isn't available at the moment, sir."
    import base64
    b64 = base64.b64encode(image_bytes).decode()

    def _do() -> str:
        msg = anthropic_client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=150,
            messages=[{
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {"type": "base64", "media_type": "image/png", "data": b64},
                    },
                    {
                        "type": "text",
                        "text": (
                            "Describe what's on this screen in 1-2 short sentences, "
                            "suitable for voice output. Be concise and specific."
                        ),
                    },
                ],
            }],
        )
        return msg.content[0].text if msg.content else "Screen captured, sir."

    try:
        return await asyncio.to_thread(_do)
    except Exception as e:
        print(f"[Vision] Error: {e}")
        return "Couldn't analyse the screen, sir."


# ── Fast action handler ────────────────────────────────────────────────────────

async def _handle_fast_action(ws: WebSocket, action: dict) -> bool:
    """Handle fast-path actions from detect_action_fast. Returns True if handled.

    Caller is responsible for sending the idle status after this returns True.
    """
    tag = action.get("action", "")

    if tag == "CALENDAR_QUERY":
        try:
            from calendar_access import get_todays_events, format_schedule_summary
            events = await asyncio.to_thread(get_todays_events)
            speech = format_schedule_summary(events)
        except Exception:
            speech = "Calendar isn't responding at the moment, sir."
        await speak_chunked(ws, speech)
        return True

    elif tag == "MAIL_QUERY":
        try:
            from mail_access import get_unread_count, format_unread_summary
            unread = await asyncio.to_thread(get_unread_count)
            speech = format_unread_summary(unread)
        except Exception:
            speech = "Mail isn't responding at the moment, sir."
        await speak_chunked(ws, speech)
        return True

    elif tag == "TASK_QUERY":
        tasks = await asyncio.to_thread(get_open_tasks)
        speech = format_tasks_for_voice(tasks)
        await speak_chunked(ws, speech)
        return True

    elif tag == "USAGE_QUERY":
        records = _read_usage_log()
        today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        summary = _summarize_usage(records, today_start)
        cost = summary["cost_usd"]
        inp = summary["input_tokens"]
        out = summary["output_tokens"]
        speech = f"Today's API usage: {inp:,} input and {out:,} output tokens, costing ${cost:.4f} USD, sir."
        await speak_chunked(ws, speech)
        return True

    elif tag == "OPEN_APP":
        payload = action.get("payload", "")
        try:
            from actions import open_app
            result = await asyncio.to_thread(open_app, payload.title())
            speech = result.get("confirmation", f"Opening {payload}, sir.")
        except Exception:
            speech = f"Opening {payload}, sir."
        await speak_chunked(ws, speech)
        return True

    elif tag == "SCREEN_QUERY":
        try:
            from actions import take_screenshot
            image_bytes = await asyncio.to_thread(take_screenshot)
            speech = await _describe_screenshot(image_bytes)
        except Exception:
            speech = "Couldn't capture the screen, sir."
        await speak_chunked(ws, speech)
        return True

    elif tag == "COMPUTER_USE_QUERY":
        instruction = action.get("payload", "")
        await _run_computer_use(ws, instruction)
        return True

    elif tag == "WAKE_BRIEF":
        try:
            import market as _market
            tickers, headlines = await asyncio.gather(
                _market.get_market_snapshot(),
                _market.get_ai_news(count=1),
            )
            market_card = _market.format_market_for_card(tickers)
            market_voice = _market.format_market_for_voice(tickers)
            weather = context_cache.weather or ""
            now = datetime.now()
            briefing_data = {
                "date": now.strftime("%A, %d %b %Y"),
                "time": now.strftime("%H:%M"),
                "weather": weather,
                "market": market_card,
                "news": headlines,
            }
            await ws.send_json({"type": "briefing_card", **briefing_data})
            ai_line = f"Top AI: {headlines[0]}." if headlines else ""
            speech = f"Good morning, sir. {market_voice} {ai_line}".strip()
        except Exception as e:
            print(f"[WAKE_BRIEF] error: {e}")
            speech = f"Good morning, sir. Markets and news are unavailable at the moment."
        await speak_chunked(ws, speech)
        return True

    return False


# ── Action dispatcher ──────────────────────────────────────────────────────────

async def _dispatch_action(ws: WebSocket, action: dict, session: SessionState) -> None:
    """Dispatch a parsed [ACTION:TAG] payload after TTS delivery."""
    tag = action.get("action", "")
    payload = action.get("payload", "")

    try:
        if tag == "COMPUTER_USE":
            _fire_and_forget(_run_computer_use(ws, payload))

        elif tag == "BUILD":
            from planner import TaskPlanner
            planner = TaskPlanner()
            first_q = planner.start_planning(payload)
            session.planner = planner
            if first_q:
                await speak_chunked(ws, first_q)
            else:
                # Bypass phrase in original request — go directly
                session.planner = None
                prompt = planner.build_prompt()
                _fire_and_forget(_run_work_session(ws, prompt))

        elif tag == "ADD_TASK":
            parts = [p.strip() for p in payload.split("|||")]
            priority = parts[0] if parts else "medium"
            title = parts[1] if len(parts) > 1 else payload
            description = parts[2] if len(parts) > 2 else ""
            due_date = parts[3] if len(parts) > 3 else ""
            await asyncio.to_thread(
                create_task, title, description, priority, due_date, "", "", []
            )
            _fire_and_forget(_telegram_notify_task(title, priority=priority, due=due_date))
            await ws.send_json({"type": "action_queued", "action": "ADD_TASK", "target": title})

        elif tag == "ADD_NOTE":
            parts = [p.strip() for p in payload.split("|||", 1)]
            topic = parts[0] if parts else ""
            content = parts[1] if len(parts) > 1 else payload
            await asyncio.to_thread(create_note, content, topic=topic)
            await ws.send_json({"type": "action_queued", "action": "ADD_NOTE", "target": topic})

        elif tag == "COMPLETE_TASK":
            try:
                task_id = int(payload.strip())
                await asyncio.to_thread(complete_task, task_id)
                await ws.send_json({"type": "action_queued", "action": "COMPLETE_TASK", "target": str(task_id)})
            except (ValueError, Exception) as e:
                print(f"[Dispatch] COMPLETE_TASK error: {e}")

        elif tag == "REMEMBER":
            await asyncio.to_thread(remember, payload)
            await ws.send_json({"type": "action_queued", "action": "REMEMBER", "target": payload[:60]})

        elif tag == "BROWSE":
            url = payload.strip()
            await ws.send_json({"type": "open_webview", "url": url})
            await ws.send_json({"type": "action_queued", "action": "BROWSE", "target": url})

        elif tag == "OPEN_APP":
            from actions import open_app
            await asyncio.to_thread(open_app, payload)
            await ws.send_json({"type": "action_queued", "action": "OPEN_APP", "target": payload})

        elif tag == "OPEN_CALENDAR":
            from actions import open_app
            await asyncio.to_thread(open_app, "Calendar")
            await ws.send_json({"type": "action_queued", "action": "OPEN_CALENDAR", "target": "Calendar"})

        elif tag == "OPEN_TERMINAL":
            from actions import open_terminal
            await asyncio.to_thread(open_terminal)
            await ws.send_json({"type": "action_queued", "action": "OPEN_TERMINAL", "target": ""})

        elif tag == "CREATE_NOTE":
            parts = [p.strip() for p in payload.split("|||", 1)]
            title = parts[0] if parts else ""
            body = parts[1] if len(parts) > 1 else ""
            from notes_access import create_apple_note
            await asyncio.to_thread(create_apple_note, title, body)
            await ws.send_json({"type": "action_queued", "action": "CREATE_NOTE", "target": title})

        elif tag == "TELEGRAM":
            parts = [p.strip() for p in payload.split("|||", 1)]
            priority = parts[0] if parts else "medium"
            msg = parts[1] if len(parts) > 1 else payload
            _fire_and_forget(_telegram_notify_task(msg, priority=priority))

        elif tag == "RESEARCH":
            try:
                from browser import research
                result = await asyncio.to_thread(research, payload)
                summary = result.summary[:500] if result.summary else f"No results for: {payload}"
                await asyncio.to_thread(create_note, summary, topic=f"Research: {payload[:40]}")
                first_url = result.sources[0].url if result.sources else ""
                if first_url:
                    await ws.send_json({"type": "open_webview", "url": first_url})
                await ws.send_json({"type": "action_queued", "action": "RESEARCH", "target": payload[:60]})
            except Exception as e:
                print(f"[Dispatch] RESEARCH error: {e}")

        elif tag == "SCREEN":
            try:
                from actions import take_screenshot
                image_bytes = await asyncio.to_thread(take_screenshot)
                description = await _describe_screenshot(image_bytes)
                await speak_chunked(ws, description)
            except Exception as e:
                print(f"[Dispatch] SCREEN error: {e}")

        elif tag == "ADO_GET_PRS":
            import ado as _ado
            try:
                prs = await _ado.get_my_prs()
                speech = _ado.format_prs_for_voice(prs)
            except Exception as e:
                print(f"[ADO] get_my_prs error: {e}")
                speech = "Couldn't fetch your pull requests, sir."
            await speak_chunked(ws, speech)

        elif tag == "ADO_MY_ITEMS":
            import ado as _ado
            try:
                items = await _ado.get_my_work_items()
                speech = _ado.format_work_items_for_voice(items)
            except Exception as e:
                print(f"[ADO] get_my_work_items error: {e}")
                speech = "Couldn't fetch your work items, sir."
            await speak_chunked(ws, speech)

        elif tag == "ADO_GET_ITEM":
            import ado as _ado
            try:
                item_id = int(payload.strip())
                item = await _ado.get_work_item(item_id)
                if item:
                    speech = f"{item.type} {item.id}: {item.title}. Status: {item.state}."
                else:
                    speech = f"Couldn't find work item {item_id}, sir."
            except ValueError:
                speech = "I need a numeric work item ID, sir."
            await speak_chunked(ws, speech)

        elif tag == "ADO_CREATE":
            import ado as _ado
            parts = [p.strip() for p in payload.split("|||", 2)]
            item_type = parts[0] if parts else "Task"
            title = parts[1] if len(parts) > 1 else payload
            desc = parts[2] if len(parts) > 2 else ""
            item = await _ado.create_work_item(item_type, title, desc)
            if item:
                speech = f"Created {item.type} {item.id}: {item.title}, sir."
            else:
                speech = "Couldn't create the work item — check your ADO config, sir."
            await speak_chunked(ws, speech)

        elif tag == "ADO_UPDATE":
            import ado as _ado
            parts = [p.strip() for p in payload.split("|||", 2)]
            try:
                item_id = int(parts[0])
                field = parts[1] if len(parts) > 1 else ""
                value = parts[2] if len(parts) > 2 else ""
                ok = await _ado.update_work_item(item_id, {field: value})
                speech = f"Updated item {item_id}, sir." if ok else f"Couldn't update item {item_id}, sir."
            except (ValueError, IndexError):
                speech = "Couldn't parse the update instruction, sir."
            await speak_chunked(ws, speech)

        elif tag == "ADO_COMMENT":
            import ado as _ado
            parts = [p.strip() for p in payload.split("|||", 2)]
            try:
                pr_id = int(parts[0])
                repo = parts[1] if len(parts) > 2 else os.getenv("ADO_PROJECT", "")
                comment = parts[2] if len(parts) > 2 else (parts[1] if len(parts) > 1 else "")
                ok = await _ado.comment_on_pr(pr_id, repo, comment)
                speech = f"Comment posted on PR {pr_id}, sir." if ok else "Couldn't post the comment, sir."
            except (ValueError, IndexError):
                speech = "Couldn't parse the comment instruction, sir."
            await speak_chunked(ws, speech)

        elif tag == "ADO_PIPELINE":
            import ado as _ado
            parts = [p.strip() for p in payload.split("|||", 1)]
            name = parts[0] if parts else "main"
            branch = parts[1] if len(parts) > 1 else "main"
            run = await _ado.trigger_pipeline(name, branch)
            if run:
                speech = f"Pipeline {run.name} triggered, sir. Run ID {run.id}."
            else:
                speech = "Couldn't find or trigger that pipeline, sir."
            await speak_chunked(ws, speech)

        elif tag == "ADO_WORK_ON":
            import ado as _ado
            codebase = os.getenv("CODEBASE_DIR", "")
            try:
                item_id = int(payload.strip())
            except ValueError:
                await speak_chunked(ws, "I need a numeric work item ID, sir.")
                return
            result = await _ado.work_on_item(item_id, codebase)
            if "error" in result:
                await speak_chunked(ws, f"Couldn't find work item {item_id}, sir.")
                return
            item = result["item"]
            folder = result["folder"]
            branch = result["branch"]
            if folder:
                folder_name = Path(folder).name
                _fire_and_forget(_run_work_session_ado(ws, result["prompt"], folder, item))
                speech = f"Checked out {branch} in {folder_name} and opening Claude Code with task context, sir."
            else:
                speech = f"Work item {item_id} fetched — {item.title} — but I couldn't find a local folder for it, sir."
            await speak_chunked(ws, speech)

        else:
            print(f"[Dispatch] Unhandled action tag: {tag}")

    except Exception as e:
        print(f"[Dispatch] {tag} error: {e}")


def _refresh_context_loop():
    """Background daemon thread: refresh weather and screen every 30s."""
    while True:
        try:
            city = os.getenv("JARVIS_CITY", "")
            if not city and context_cache.lat and context_cache.lng:
                # Use GPS coordinates from device (most accurate)
                location = f"{context_cache.lat:.4f},{context_cache.lng:.4f}"
            elif not city:
                # Fallback: IP-based city detection
                try:
                    with urllib.request.urlopen("http://ip-api.com/json/?fields=city", timeout=4) as r:
                        city = json.loads(r.read().decode()).get("city", "")
                except Exception:
                    pass
                location = urllib.parse.quote(city) if city else ""
            else:
                location = urllib.parse.quote(city)
            weather_url = f"https://wttr.in/{location}?format=%l:+%C,+%t" if location else "https://wttr.in/?format=%l:+%C,+%t"
            with urllib.request.urlopen(weather_url, timeout=5) as resp:
                context_cache.weather = resp.read().decode().strip()
        except Exception as e:
            print(f"[ctx] weather refresh error: {e}")

        try:
            script = 'tell application "System Events" to get name of every process whose visible is true'
            result = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True, text=True, timeout=5,
            )
            if result.returncode == 0:
                context_cache.screen = result.stdout.strip()[:200]
        except Exception as e:
            print(f"[ctx] screen refresh error: {e}")

        # Calendar context
        try:
            from calendar_access import get_todays_events, format_events_for_context
            events = get_todays_events()
            context_cache.calendar = format_events_for_context(events)
        except Exception as e:
            print(f"[ctx] calendar refresh error: {e}")

        # Mail context
        try:
            from mail_access import get_unread_count, format_unread_summary
            unread = get_unread_count()
            context_cache.mail = format_unread_summary(unread)
        except Exception as e:
            print(f"[ctx] mail refresh error: {e}")

        time.sleep(30)


_ctx_thread = threading.Thread(target=_refresh_context_loop, daemon=True)
_ctx_thread.start()


# ── Session summary ───────────────────────────────────────────────────────────

async def _update_session_summary(session: "SessionState") -> None:
    if not anthropic_client or not session.history:
        return
    old_messages = session.history[:-20]
    if not old_messages:
        return
    context = "\n".join(
        f"{m['role']}: {m['content'][:200]}" for m in old_messages[-30:]
    )
    try:
        msg = await asyncio.to_thread(
            anthropic_client.messages.create,
            model="claude-haiku-4-5-20251001",
            max_tokens=300,
            system=(
                "Summarize this conversation history in 2-3 sentences. "
                "Focus on key facts, decisions, and context that would help continue the conversation."
            ),
            messages=[{"role": "user", "content": context}],
        )
        session.session_summary = msg.content[0].text
    except Exception as e:
        print(f"[summary] Error: {e}")


# ── LLM response generation ───────────────────────────────────────────────────

async def generate_response(
    text: str,
    history: list[dict],
    last_response: str = "",
    session_summary: str = "",
) -> str:
    """Stream Claude Sonnet, return full response text."""
    if not anthropic_client:
        return "The Anthropic API key isn't configured, sir."

    now_str = datetime.now().strftime("%A, %B %d, %Y at %I:%M %p")
    system_parts = [
        JARVIS_SYSTEM_PROMPT.format(
            user_name=USER_NAME,
            current_time=now_str,
            weather_info=context_cache.weather or "unavailable",
            screen_context=context_cache.screen or "unknown",
            calendar_context=context_cache.calendar or "Not loaded yet.",
            mail_context=context_cache.mail or "Not loaded yet.",
            active_tasks=format_tasks_for_voice(await asyncio.to_thread(get_open_tasks)),
            dispatch_context="",
            known_projects="",
        )
    ]

    mem_ctx = await asyncio.to_thread(build_memory_context, text)
    if mem_ctx:
        system_parts.append(f"\n\nMEMORY CONTEXT:\n{mem_ctx}")
    if session_summary:
        system_parts.append(f"\n\nSESSION SUMMARY:\n{session_summary}")
    if last_response:
        system_parts.append(f"\n\nYOUR LAST RESPONSE (do not repeat):\n{last_response[:150]}")

    system = "\n".join(system_parts)
    messages = history[-20:] + [{"role": "user", "content": text}]

    def _do_stream() -> str:
        result = ""
        with anthropic_client.messages.stream(
            model="claude-sonnet-4-6",
            max_tokens=1024,
            system=system,
            messages=messages,
        ) as stream:
            for chunk in stream.text_stream:
                result += chunk
            try:
                usage = stream.get_final_message().usage
                log_usage("api", usage.input_tokens, usage.output_tokens)
            except Exception:
                pass
        return result

    try:
        full_text = await asyncio.to_thread(_do_stream)
    except Exception as e:
        print(f"[LLM] Error: {e}")
        full_text = "My apologies — a brief hiccup on the line, sir."

    return full_text


# ── TTS: ElevenLabs Turbo ─────────────────────────────────────────────────────

async def _synthesize_elevenlabs(text: str) -> Optional[bytes]:
    global _elevenlabs_disabled
    if _elevenlabs_disabled or not ELEVENLABS_API_KEY:
        return None
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                f"{ELEVENLABS_API_URL}/{ELEVENLABS_VOICE_ID}",
                headers={
                    "xi-api-key": ELEVENLABS_API_KEY,
                    "Content-Type": "application/json",
                    "Accept": "audio/mpeg",
                },
                json={
                    "text": text,
                    "model_id": ELEVENLABS_MODEL_ID,
                    "voice_settings": {
                        "stability": 0.45,
                        "similarity_boost": 0.75,
                        "style": 0.35,
                        "use_speaker_boost": True,
                    },
                },
            )
        if resp.status_code in (401, 402, 403, 429):
            print(f"[TTS] ElevenLabs disabled for session (HTTP {resp.status_code})")
            _elevenlabs_disabled = True
            return None
        resp.raise_for_status()
        return resp.content
    except Exception as e:
        print(f"[TTS] ElevenLabs error: {e}")
        return None


async def _synthesize_fish(text: str) -> Optional[bytes]:
    if not FISH_API_KEY:
        return None
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                FISH_API_URL,
                headers={
                    "Authorization": f"Bearer {FISH_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={"text": text, "reference_id": FISH_VOICE_ID, "format": "mp3"},
            )
        resp.raise_for_status()
        return resp.content
    except Exception as e:
        print(f"[TTS] Fish error: {e}")
        return None


async def _synthesize_say(text: str) -> None:
    """Speak via macOS `say`. Audio goes directly to speakers."""
    try:
        safe = text.replace('"', '\\"')
        proc = await asyncio.create_subprocess_exec(
            "say", "-v", "Daniel", safe,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        await asyncio.wait_for(proc.wait(), timeout=30)
    except Exception as e:
        print(f"[TTS] say error: {e}")


async def synthesize_speech(text: str) -> tuple[Optional[bytes], str]:
    """
    Try TTS providers in priority order.
    Returns (audio_bytes_or_None, provider_name).
    provider_name: "elevenlabs" | "fish" | "say" | "none"
    """
    if not text.strip():
        return None, "none"

    if TTS_PROVIDER in ("elevenlabs", "auto"):
        audio = await _synthesize_elevenlabs(text)
        if audio:
            return audio, "elevenlabs"

    if TTS_PROVIDER in ("fish", "auto"):
        audio = await _synthesize_fish(text)
        if audio:
            return audio, "fish"

    # Last resort: macOS say — caller (speak_chunked) is responsible for playing
    return None, "say"


# ── Usage logging ─────────────────────────────────────────────────────────────

_USAGE_LOG = _SERVER_DIR / "data" / "usage_log.jsonl"


def log_usage(entry_type: str, input_tokens: int = 0, output_tokens: int = 0):
    _USAGE_LOG.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "ts": time.time(),
        "date": datetime.now().strftime("%Y-%m-%d"),
        "type": entry_type,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
    }
    try:
        with open(_USAGE_LOG, "a") as f:
            f.write(json.dumps(record) + "\n")
    except Exception:
        pass


# ── Chunked TTS delivery ──────────────────────────────────────────────────────

async def speak_chunked(
    ws: WebSocket,
    text: str,
    full_text_for_ui: Optional[str] = None,
) -> bool:
    """
    Deliver speech in natural chunks over WebSocket.
    Sends status:speaking, then audio chunks with inter-chunk pauses.
    Falls back to macOS `say` on cloud TTS failure.
    Returns True on success.
    """
    if not text.strip():
        return False

    await ws.send_json({"type": "status", "state": "speaking"})

    chunks = chunk_text(text)
    cloud_failed = False
    first_chunk = True

    for chunk_val, pause in chunks:
        if not chunk_val.strip():
            continue

        if not cloud_failed:
            audio_bytes, provider = await synthesize_speech(chunk_val)

            if provider == "say":
                cloud_failed = True
                await ws.send_json({"type": "tts_fallback", "message": "switching to local voice"})
                if first_chunk:
                    ui_text = full_text_for_ui or text
                    await ws.send_json({"type": "text", "text": ui_text})
                    first_chunk = False
                await _synthesize_say(chunk_val)
            elif audio_bytes:
                b64 = base64.b64encode(audio_bytes).decode()
                msg: dict = {"type": "audio", "data": b64}
                if first_chunk:
                    msg["text"] = full_text_for_ui or text
                    first_chunk = False
                await ws.send_json(msg)
            else:
                cloud_failed = True
                await ws.send_json({"type": "tts_fallback", "message": "switching to local voice"})
                if first_chunk:
                    ui_text = full_text_for_ui or text
                    await ws.send_json({"type": "text", "text": ui_text})
                    first_chunk = False
                await _synthesize_say(chunk_val)
        else:
            await _synthesize_say(chunk_val)

        if pause > _MERGE_IF_PAUSE_BELOW:
            await asyncio.sleep(pause)

    return True


# ── Session state ─────────────────────────────────────────────────────────────

@dataclass
class SessionState:
    history: list[dict] = field(default_factory=list)
    last_response: str = ""
    session_summary: str = ""
    turn_count: int = 0
    planner: object = None  # TaskPlanner when BUILD is in progress
    language: str = "en"   # STT language code (e.g. "en", "cs", "de")


# ── WebSocket handler ─────────────────────────────────────────────────────────

_active_websockets: set[WebSocket] = set()
_last_connection_time: float = 0.0
_wake_pending: bool = False
_wake_pending_ts: float = 0.0

_agent_registry: list[dict] = []
_AGENT_MAX = 20


def _agent_set_status(agent_id: str, status: str, output: str = "") -> None:
    for a in _agent_registry:
        if a["id"] == agent_id:
            a["status"] = status
            if output:
                a["output"] = output[-2000:]
            return


def _agents_for_broadcast() -> list[dict]:
    now = time.time()
    return [
        {
            "id": a["id"],
            "name": a["name"],
            "status": a["status"],
            "elapsed": int(now - a["started"]),
            "output": (a.get("output", "") or "")[-500:],
        }
        for a in _agent_registry[-10:]
    ]

# ── Computer Use runner ───────────────────────────────────────────────────────

async def _run_computer_use(ws: WebSocket, instruction: str) -> None:
    """Run a Computer Use task and deliver the result via WebSocket speech."""
    if not anthropic_client:
        await speak_chunked(ws, "Computer Use requires the Anthropic API key, sir.")
        return
    try:
        from computer_use import execute_task
        await ws.send_json({"type": "status", "state": "working"})
        result = await asyncio.to_thread(execute_task, instruction, anthropic_client, 5)
        summary = result[:150] + "..." if len(result) > 150 else result
        await speak_chunked(ws, summary or "Done, sir.")
    except Exception as e:
        print(f"[ComputerUse] Error: {e}")
        await speak_chunked(ws, "Computer Use ran into a problem, sir.")


# ── Work session runner ───────────────────────────────────────────────────────

async def _run_work_session(ws: WebSocket, prompt: str) -> None:
    """Spawn a WorkSession, send the prompt to Claude Code, notify via WebSocket."""
    from work_mode import WorkSession
    import re as _re, time as _time
    words = _re.findall(r"[a-z0-9]+", prompt.lower())[:4]
    name = "-".join(words) or "jarvis-project"
    suffix = str(int(_time.time()))[-4:]
    project_dir = str(Path.home() / "Desktop" / f"{name}-{suffix}")
    Path(project_dir).mkdir(parents=True, exist_ok=True)

    session = WorkSession()
    session.start(project_dir, name)
    _agent_registry.append({
        "id": name,
        "name": f"Claude Code — {name}",
        "status": "running",
        "started": time.time(),
        "output": "",
    })
    if len(_agent_registry) > _AGENT_MAX:
        _agent_registry.pop(0)

    await ws.send_json({"type": "status", "state": "working"})
    await ws.send_json({"type": "task_spawned", "task_id": name, "prompt": prompt[:80]})
    print(f"[Build] Starting {name} in {project_dir}")

    try:
        result = await asyncio.to_thread(session.send, prompt)
        _agent_set_status(name, "done", result)
        summary = result[:150] + "..." if len(result) > 150 else result
        await ws.send_json({"type": "task_complete", "task_id": name, "name": name, "summary": summary})
        speech = f"Done, sir. {summary[:100]}"
        await speak_chunked(ws, speech)
    except Exception as e:
        print(f"[Build] Error: {e}")
        _agent_set_status(name, "failed")
        await speak_chunked(ws, "The build ran into a problem, sir. Check the terminal.")


async def _run_work_session_ado(ws: WebSocket, prompt: str, working_dir: str, item) -> None:
    """Spawn a Claude Code session in an existing project folder with ADO work item context."""
    from work_mode import WorkSession
    name = f"ado-{item.id}-{item.type.lower()}"

    try:
        session = WorkSession()
        session.start(working_dir, name)
    except Exception as e:
        print(f"[ADO] Session start error: {e}")
        await speak_chunked(ws, "Couldn't start Claude Code, sir. Check the project folder.")
        return

    _agent_registry.append({
        "id": name,
        "name": f"Claude Code — {Path(working_dir).name}",
        "status": "running",
        "started": time.time(),
        "output": "",
    })
    if len(_agent_registry) > _AGENT_MAX:
        _agent_registry.pop(0)

    await ws.send_json({"type": "status", "state": "working"})
    await ws.send_json({"type": "task_spawned", "task_id": name, "prompt": prompt[:80]})
    print(f"[ADO] Starting Claude Code for {item.type} #{item.id} in {working_dir}")

    try:
        result = await asyncio.to_thread(session.send, prompt)
        _agent_set_status(name, "done", result)
        summary = result[:150] + "..." if len(result) > 150 else result
        await ws.send_json({"type": "task_complete", "task_id": name, "name": name, "summary": summary})
        await speak_chunked(ws, f"Done with {item.type} {item.id}, sir. {summary[:80]}")
    except Exception as e:
        print(f"[ADO] Session error: {e}")
        _agent_set_status(name, "failed")
        await speak_chunked(ws, "The Claude Code session ran into a problem, sir.")


# ── WebSocket briefing ────────────────────────────────────────────────────────

async def _check_weather(ws: WebSocket) -> dict:
    """Boot check: weather from cache."""
    try:
        detail = context_cache.weather or "unavailable"
        status = "ok" if context_cache.weather else "error"
        await ws.send_json({"type": "boot_progress", "system": "weather", "status": status, "detail": detail})
        return {"system": "weather", "status": status, "detail": detail}
    except Exception:
        await ws.send_json({"type": "boot_progress", "system": "weather", "status": "error", "detail": "unavailable"})
        return {"system": "weather", "status": "error", "detail": ""}


async def _check_market(ws: WebSocket) -> dict:
    """Boot check: fetch market data."""
    try:
        import market as _market
        tickers = await asyncio.wait_for(_market.get_market_snapshot(), timeout=5.0)
        if tickers:
            parts = []
            for t in tickers[:2]:  # show top 2 on card
                arrow = "▲" if t["change_pct"] >= 0 else "▼"
                parts.append(f"{t['name']} {arrow}{abs(t['change_pct']):.1f}%")
            detail = " · ".join(parts)
            await ws.send_json({"type": "boot_progress", "system": "market", "status": "ok", "detail": detail})
            return {"system": "market", "status": "ok", "detail": detail, "tickers": tickers}
        raise ValueError("no tickers")
    except Exception:
        await ws.send_json({"type": "boot_progress", "system": "market", "status": "error", "detail": "unavailable"})
        return {"system": "market", "status": "error", "detail": ""}


async def _check_calendar(ws: WebSocket) -> dict:
    """Boot check: today's calendar events."""
    try:
        from calendar_access import get_todays_events
        events = await asyncio.wait_for(asyncio.to_thread(get_todays_events), timeout=5.0)
        count = len(events)
        if count == 0:
            detail = "No meetings today"
        else:
            first = next((e for e in events if not e.get("all_day")), None)
            first_str = f", first at {first['start']}" if first else ""
            detail = f"{count} meeting{'s' if count != 1 else ''}{first_str}"
        await ws.send_json({"type": "boot_progress", "system": "calendar", "status": "ok", "detail": detail})
        return {"system": "calendar", "status": "ok", "detail": detail, "events": events}
    except Exception:
        await ws.send_json({"type": "boot_progress", "system": "calendar", "status": "error", "detail": "unavailable"})
        return {"system": "calendar", "status": "error", "detail": ""}


async def _check_email(ws: WebSocket) -> dict:
    """Boot check: unread email count."""
    try:
        from mail_access import get_unread_count
        unread = await asyncio.wait_for(asyncio.to_thread(get_unread_count), timeout=5.0)
        total = unread.get("total", 0)
        detail = "Inbox clear" if total == 0 else f"{total} unread"
        await ws.send_json({"type": "boot_progress", "system": "email", "status": "ok", "detail": detail})
        return {"system": "email", "status": "ok", "detail": detail, "total": total}
    except Exception:
        await ws.send_json({"type": "boot_progress", "system": "email", "status": "error", "detail": "unavailable"})
        return {"system": "email", "status": "error", "detail": ""}


async def _check_system(ws: WebSocket) -> dict:
    """Boot check: API connectivity (Anthropic + Groq)."""
    try:
        issues = []
        if not ANTHROPIC_API_KEY:
            issues.append("Anthropic key missing")
        if not GROQ_API_KEY:
            issues.append("Groq key missing")
        if issues:
            detail = ", ".join(issues)
            await ws.send_json({"type": "boot_progress", "system": "system", "status": "error", "detail": detail})
            return {"system": "system", "status": "error", "detail": detail}
        # Quick ping to Anthropic
        await asyncio.wait_for(
            asyncio.to_thread(
                lambda: anthropic_client.models.list() if anthropic_client else None
            ),
            timeout=4.0,
        )
        await ws.send_json({"type": "boot_progress", "system": "system", "status": "ok", "detail": "All APIs online"})
        return {"system": "system", "status": "ok", "detail": "All APIs online"}
    except Exception:
        await ws.send_json({"type": "boot_progress", "system": "system", "status": "ok", "detail": "Keys configured"})
        return {"system": "system", "status": "ok", "detail": "Keys configured"}


def _build_speech(results: list, hour: int, welcome: bool = False) -> str:
    """Build one condensed spoken briefing from boot check results."""
    if welcome:
        parts = ["Welcome home, sir."]
    else:
        if hour < 12:
            greeting = "Good morning, sir."
        elif hour < 17:
            greeting = "Good afternoon, sir."
        else:
            greeting = "Good evening, sir."

        ok_count = sum(1 for r in results if isinstance(r, dict) and r.get("status") == "ok")
        failed = len(results) - ok_count
        if failed > 2:
            opener = "Most systems online, sir."
        else:
            opener = "All systems ready."

        parts = [opener, greeting]

    by_system = {r["system"]: r for r in results if isinstance(r, dict) and r.get("status") == "ok"}

    if "weather" in by_system:
        parts.append(f"It's {by_system['weather']['detail']}.")

    if "market" in by_system and by_system["market"].get("tickers"):
        import market as _market
        parts.append(_market.format_market_for_voice(by_system["market"]["tickers"]))

    if "calendar" in by_system:
        parts.append(f"{by_system['calendar']['detail']}.")

    if "email" in by_system:
        total = by_system["email"].get("total", 0)
        if total == 0:
            parts.append("Inbox is clear.")
        else:
            parts.append(f"{total} unread email{'s' if total != 1 else ''}.")

    return " ".join(parts)


async def _send_briefing(ws: WebSocket, speak: bool = True, welcome: bool = False) -> None:
    """Cinematic boot sequence: optional welcome → 5 parallel checks → live card progress → spoken summary."""
    try:
        now_dt = datetime.now()

        if welcome:
            await ws.send_json({"type": "boot_welcome"})
            await asyncio.sleep(0.5)

        # Phase 1: show card skeleton immediately
        await ws.send_json({
            "type": "boot_start",
            "systems": ["weather", "market", "calendar", "email", "system"],
        })

        # Phase 2: run all checks concurrently — each emits boot_progress as it resolves
        results = await asyncio.gather(
            _check_weather(ws),
            _check_market(ws),
            _check_calendar(ws),
            _check_email(ws),
            _check_system(ws),
            return_exceptions=True,
        )
        # Normalise exceptions to error dicts
        clean: list[dict] = []
        for i, r in enumerate(results):
            systems = ["weather", "market", "calendar", "email", "system"]
            if isinstance(r, dict):
                clean.append(r)
            else:
                clean.append({"system": systems[i], "status": "error", "detail": ""})

        # Phase 3: speak summary if requested
        if speak:
            speech = _build_speech(clean, now_dt.hour, welcome=welcome)
            await ws.send_json({"type": "status", "state": "thinking"})
            await speak_chunked(ws, speech)
            await ws.send_json({"type": "status", "state": "idle"})

    except Exception as e:
        print(f"[WS] Briefing error: {e}")


@app.websocket("/ws/voice")
async def websocket_voice(websocket: WebSocket):
    global _last_connection_time, _wake_pending, _wake_pending_ts
    await websocket.accept()
    _active_websockets.add(websocket)
    session = SessionState()
    session.language = GROQ_STT_LANGUAGE
    print("[WS] Client connected")

    now = time.time()
    speak_greeting = now - _last_connection_time > 60
    welcome = False
    if _wake_pending and (now - _wake_pending_ts) < 15:
        _wake_pending = False
        welcome = True
        speak_greeting = True
    _fire_and_forget(_send_briefing(websocket, speak=speak_greeting, welcome=welcome))
    _last_connection_time = now

    try:
        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type", "")

            if msg_type == "transcript":
                text = data.get("text", "").strip()
                if text:
                    await _handle_message(websocket, session, text)

            elif msg_type == "audio_data":
                b64 = data.get("data", "")
                if b64:
                    audio_bytes = base64.b64decode(b64)
                    fmt = data.get("format", "webm")  # "wav", "webm", "mp4"
                    ct = f"audio/{fmt}"
                    text = await transcribe_audio(audio_bytes, language=session.language, content_type=ct)
                    if text:
                        await _handle_message(websocket, session, text)

            elif msg_type == "fix_self":
                await websocket.send_json({"type": "status", "state": "thinking"})
                await speak_chunked(
                    websocket,
                    "Running self-diagnostics, sir. One moment.",
                )
                await websocket.send_json({"type": "status", "state": "idle"})

            else:
                if msg_type:
                    print(f"[WS] Unknown message type: {msg_type}")

    except WebSocketDisconnect:
        print("[WS] Client disconnected")
    except Exception as e:
        print(f"[WS] Error: {e}")
    finally:
        _active_websockets.discard(websocket)


async def _handle_message(websocket: WebSocket, session: SessionState, text: str):
    """Process one user message: echo-filter → fast-path → LLM → TTS → action dispatch → memory."""
    # Echo filter
    if is_echo(text, session.last_response):
        print(f"[WS] Echo discarded: {text[:60]}")
        return

    # STT corrections
    text = apply_stt_corrections(text)
    print(f"[WS] User: {text}")

    # Active planner: route directly to planner — skip fast-path and LLM
    if session.planner is not None and not session.planner.is_done():
        await websocket.send_json({"type": "status", "state": "thinking"})
        try:
            next_q = session.planner.process_answer(text)
            if next_q:
                await speak_chunked(websocket, next_q)
            else:
                # All questions answered — launch work session
                prompt = session.planner.build_prompt()
                session.planner = None
                _fire_and_forget(_run_work_session(websocket, prompt))
        finally:
            await websocket.send_json({"type": "status", "state": "idle"})
        return

    # Signal thinking
    await websocket.send_json({"type": "status", "state": "thinking"})

    # Fast-path: handle obvious commands without calling LLM
    fast_action = detect_action_fast(text)
    if fast_action:
        if fast_action.get("action") == "LANG_SWITCH":
            lang_code = fast_action.get("payload", "en")
            session.language = lang_code
            lang_names = {"cs": "Czech", "en": "English", "de": "German",
                          "fr": "French", "es": "Spanish", "pt": "Portuguese", "it": "Italian"}
            lang_name = lang_names.get(lang_code, lang_code)
            await speak_chunked(websocket, f"Switching to {lang_name}, sir.")
            await websocket.send_json({"type": "status", "state": "idle"})
            return
        handled = await _handle_fast_action(websocket, fast_action)
        if handled:
            await websocket.send_json({"type": "status", "state": "idle"})
            return

    try:
        # Generate LLM response
        response = await generate_response(
            text,
            session.history,
            session.last_response,
            session.session_summary,
        )

        # Extract action tag before stripping markdown
        speech_text_raw, action = extract_action(response)
        print(f"[WS] JARVIS: {speech_text_raw[:80] + ('...' if len(speech_text_raw) > 80 else '')}")
        if action:
            print(f"[WS] Action: {action.get('action')} — {action.get('payload', '')[:60]}")

        # Strip markdown for TTS
        speech_text = strip_markdown(speech_text_raw)

        # Deliver speech
        await speak_chunked(websocket, speech_text, full_text_for_ui=response)

        # Dispatch action after speech (fire-and-forget)
        if action:
            _fire_and_forget(_dispatch_action(websocket, action, session))

        # Update session state
        session.history.append({"role": "user", "content": text})
        session.history.append({"role": "assistant", "content": response})
        if len(session.history) > 60:
            session.history = session.history[-60:]
        session.last_response = response
        session.turn_count += 1

        # Rolling session summary every 5 turns when history is large
        if session.turn_count % 5 == 0 and len(session.history) > 20:
            _fire_and_forget(_update_session_summary(session))

        # Extract memories asynchronously
        if len(text) > 15 and anthropic_client:
            _fire_and_forget(extract_memories(text, response, anthropic_client))

    finally:
        await websocket.send_json({"type": "status", "state": "idle"})


# ── REST: usage ───────────────────────────────────────────────────────────────

_SESSION_START = time.time()

_INPUT_COST_PER_M  = 3.00   # USD per million input tokens (Sonnet)
_OUTPUT_COST_PER_M = 15.00  # USD per million output tokens (Sonnet)


def _read_usage_log() -> list[dict]:
    if not _USAGE_LOG.exists():
        return []
    records = []
    try:
        with open(_USAGE_LOG) as f:
            for line in f:
                line = line.strip()
                if line:
                    records.append(json.loads(line))
    except Exception:
        pass
    return records


def _summarize_usage(records: list[dict], since: float) -> dict:
    inp = sum(r.get("input_tokens", 0) for r in records if r.get("ts", 0) >= since)
    out = sum(r.get("output_tokens", 0) for r in records if r.get("ts", 0) >= since)
    cost = inp * _INPUT_COST_PER_M / 1_000_000 + out * _OUTPUT_COST_PER_M / 1_000_000
    return {"input_tokens": inp, "output_tokens": out, "cost_usd": round(cost, 4)}


@app.get("/api/usage")
async def api_usage():
    records = _read_usage_log()
    today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    week_start  = today_start - 6 * 86400
    month_start = today_start - 29 * 86400
    return {
        "session":  _summarize_usage(records, _SESSION_START),
        "today":    _summarize_usage(records, today_start),
        "week":     _summarize_usage(records, week_start),
        "month":    _summarize_usage(records, month_start),
        "all_time": _summarize_usage(records, 0),
    }


# ── REST: projects ────────────────────────────────────────────────────────────

def scan_projects() -> list[dict]:
    """Scan ~/Desktop and CODEBASE_DIR for git repositories."""
    scan_dirs = [Path.home() / "Desktop"]
    codebase = os.getenv("CODEBASE_DIR", "")
    if codebase and Path(codebase).is_dir():
        scan_dirs.append(Path(codebase))

    projects: list[dict] = []
    seen: set[str] = set()

    for base in scan_dirs:
        source = "codebase" if str(base) == codebase else "desktop"
        try:
            entries = list(base.iterdir())
        except Exception:
            continue
        for entry in entries:
            if not entry.is_dir() or not (entry / ".git").is_dir():
                continue
            key = str(entry.resolve())
            if key in seen:
                continue
            seen.add(key)
            proj: dict = {
                "name": entry.name,
                "path": str(entry),
                "branch": "",
                "last_commit": "",
                "dirty": False,
                "source": source,
            }
            try:
                head = (entry / ".git" / "HEAD").read_text().strip()
                proj["branch"] = head.removeprefix("ref: refs/heads/") if head.startswith("ref: refs/heads/") else head[:7]
            except Exception:
                pass
            try:
                r = subprocess.run(
                    ["git", "log", "-1", "--format=%h %s"],
                    capture_output=True, text=True, timeout=5, cwd=str(entry),
                )
                proj["last_commit"] = r.stdout.strip()[:80]
            except Exception:
                pass
            try:
                r = subprocess.run(
                    ["git", "status", "--porcelain"],
                    capture_output=True, text=True, timeout=5, cwd=str(entry),
                )
                proj["dirty"] = bool(r.stdout.strip())
            except Exception:
                pass
            projects.append(proj)
    return sorted(projects, key=lambda p: p["name"])


@app.get("/api/projects")
async def api_projects():
    projects = await asyncio.to_thread(scan_projects)
    return {"projects": projects}


# ── REST: settings ────────────────────────────────────────────────────────────

def _env_path() -> Path:
    return _SERVER_DIR / ".env"


def _read_env() -> dict[str, str]:
    """Read .env file as a key→value dict, preserving comments."""
    env_path = _env_path()
    if not env_path.exists():
        return {}
    result: dict[str, str] = {}
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, _, v = line.partition("=")
            result[k.strip()] = v.strip()
    return result


def _write_env_key(key: str, value: str) -> None:
    """Update or append a key in the .env file."""
    env_path = _env_path()
    lines: list[str] = env_path.read_text().splitlines() if env_path.exists() else []
    found = False
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith(f"{key}=") or stripped.startswith(f"# {key}="):
            lines[i] = f"{key}={value}"
            found = True
            break
    if not found:
        lines.append(f"{key}={value}")
    env_path.write_text("\n".join(lines) + "\n")


@app.get("/api/settings/status")
async def settings_status():
    env = _read_env()
    return {
        "anthropic_key": bool(env.get("ANTHROPIC_API_KEY")),
        "groq_key": bool(env.get("GROQ_API_KEY")),
        "elevenlabs_key": bool(env.get("ELEVENLABS_API_KEY")),
        "fish_key": bool(env.get("FISH_API_KEY")),
        "telegram_configured": bool(env.get("TELEGRAM_BOT_TOKEN") and env.get("TELEGRAM_CHAT_ID")),
        "server_port": DEFAULT_PORT,
    }


@app.get("/api/settings/preferences")
async def settings_get_preferences():
    env = _read_env()
    return {
        "user_name": env.get("USER_NAME", "sir"),
        "calendar_accounts": env.get("CALENDAR_ACCOUNTS", ""),
    }


class _PreferencesBody(BaseModel):
    user_name: str = ""
    calendar_accounts: str = ""


@app.post("/api/settings/preferences")
async def settings_save_preferences(body: _PreferencesBody):
    if body.user_name:
        _write_env_key("USER_NAME", body.user_name)
    if body.calendar_accounts is not None:
        _write_env_key("CALENDAR_ACCOUNTS", body.calendar_accounts)
    return {"ok": True}


class _KeyBody(BaseModel):
    key_name: str
    key_value: str


@app.post("/api/settings/keys")
async def settings_save_key(body: _KeyBody):
    if not body.key_name or not body.key_value:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="key_name and key_value required")
    allowed = {
        "ANTHROPIC_API_KEY", "GROQ_API_KEY", "ELEVENLABS_API_KEY",
        "FISH_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID",
        "ELEVENLABS_VOICE_ID", "FISH_VOICE_ID", "USER_NAME", "CALENDAR_ACCOUNTS",
    }
    if body.key_name not in allowed:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail=f"Unknown key: {body.key_name}")
    _write_env_key(body.key_name, body.key_value)
    return {"ok": True}


@app.post("/api/settings/test-anthropic")
async def settings_test_anthropic(request: Request):
    body = await request.json()
    key = body.get("key", "")
    if not key:
        return {"ok": False, "error": "No key provided"}
    try:
        import anthropic as _anthropic_test
        c = _anthropic_test.Anthropic(api_key=key)
        def _ping():
            c.messages.create(
                model="claude-haiku-4-5-20251001",
                max_tokens=5,
                messages=[{"role": "user", "content": "hi"}],
            )
        await asyncio.to_thread(_ping)
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "error": str(e)[:100]}


@app.post("/api/settings/test-fish")
async def settings_test_fish(request: Request):
    body = await request.json()
    key = body.get("key", "")
    if not key:
        return {"ok": False, "error": "No key provided"}
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                "https://api.fish.audio/v1/model",
                headers={"Authorization": f"Bearer {key}"},
            )
        return {"ok": resp.status_code == 200}
    except Exception as e:
        return {"ok": False, "error": str(e)[:100]}


# ── REST: ambient audio ───────────────────────────────────────────────────────

@app.get("/api/ambient/list")
async def api_ambient_list():
    """Return list of audio files in JARVIS_AMBIENT_DIR."""
    if not JARVIS_AMBIENT_DIR or not JARVIS_AMBIENT_DIR.is_dir():
        return {"files": [], "enabled": False}
    exts = {".mp3", ".wav", ".ogg", ".m4a", ".flac"}
    files = sorted(
        f.name for f in JARVIS_AMBIENT_DIR.iterdir()
        if f.is_file() and f.suffix.lower() in exts
    )
    return {"files": files, "enabled": True}


@app.get("/api/ambient/{filename}")
async def api_ambient_file(filename: str):
    """Serve a single ambient audio file."""
    from fastapi import HTTPException
    from fastapi.responses import FileResponse
    if not JARVIS_AMBIENT_DIR or not JARVIS_AMBIENT_DIR.is_dir():
        raise HTTPException(status_code=404, detail="Ambient directory not configured")
    safe_name = Path(filename).name  # strip any directory traversal
    file_path = JARVIS_AMBIENT_DIR / safe_name
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(str(file_path))


# ── REST: wake ────────────────────────────────────────────────────────────────

@app.post("/api/wake")
async def api_wake(request: Request):
    """Trigger a cinematic wake briefing. Sets _wake_pending for next WS connect (within 15s)."""
    global _wake_pending, _wake_pending_ts
    if JARVIS_WAKE_KEY:
        provided = request.headers.get("X-Jarvis-Wake-Key", "")
        if provided != JARVIS_WAKE_KEY:
            from fastapi import HTTPException
            raise HTTPException(status_code=401, detail="Invalid wake key")
    _wake_pending = True
    _wake_pending_ts = time.time()
    live = list(_active_websockets)
    for ws in live:
        _fire_and_forget(_send_briefing(ws, welcome=True))
    if live:
        _wake_pending = False  # consumed by active connections
    return {"status": "ok", "clients": len(live)}


# ── REST: restart ─────────────────────────────────────────────────────────────

@app.post("/api/restart")
async def api_restart():
    async def _do_restart():
        await asyncio.sleep(2)
        import sys
        os.execv(sys.executable, [sys.executable] + sys.argv)
    asyncio.create_task(_do_restart())
    return {"status": "restarting"}


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="JARVIS server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--reload", action="store_true")
    parser.add_argument("--ssl", action="store_true")
    args = parser.parse_args()

    ssl_keyfile = None
    ssl_certfile = None
    no_ssl = os.getenv("JARVIS_NO_SSL", "").lower() in ("1", "true", "yes")
    if not no_ssl and (args.ssl or ((_SERVER_DIR / "cert.pem").exists() and (_SERVER_DIR / "key.pem").exists())):
        ssl_keyfile = str(_SERVER_DIR / "key.pem")
        ssl_certfile = str(_SERVER_DIR / "cert.pem")

    uvicorn.run(
        "server:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        ws_ping_interval=20,
        ws_ping_timeout=20,
        ssl_keyfile=ssl_keyfile,
        ssl_certfile=ssl_certfile,
    )
