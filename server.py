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
FISH_API_KEY         = os.getenv("FISH_API_KEY", "")

# ── FastAPI app ──────────────────────────────────────────────────────────────
app = FastAPI(title="JARVIS", version="0.2.0")

_ORIGINS = [
    "http://localhost:5173", "https://localhost:5173",
    "http://localhost:8340", "https://localhost:8340",
    "http://127.0.0.1:5173", "https://127.0.0.1:5173",
    "http://127.0.0.1:8340", "https://127.0.0.1:8340",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── REST: health ─────────────────────────────────────────────────────────────
@app.get("/api/health")
async def health():
    return {"status": "online", "name": "JARVIS", "version": "0.2.0"}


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
_MERGE_IF_PAUSE_BELOW = 0.35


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
"""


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
    if args.ssl or ((_SERVER_DIR / "cert.pem").exists() and (_SERVER_DIR / "key.pem").exists()):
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
