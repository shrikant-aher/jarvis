"""JARVIS Wake Listener — double clap + Groq Whisper phrase → launch JARVIS."""
from __future__ import annotations

import io
import logging
import os
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path

import httpx
import numpy as np
import sounddevice as sd
from dotenv import load_dotenv
from groq import Groq

# ── Config ────────────────────────────────────────────────────────────────────

JARVIS_DIR = Path(__file__).parent
load_dotenv(JARVIS_DIR / ".env")

SAMPLE_RATE = 16_000
CHUNK_SIZE = 512
CLAP_THRESHOLD = float(os.getenv("JARVIS_CLAP_THRESHOLD", "0.30"))
CLAP_WINDOW = 1.5       # seconds between two claps
RECORD_SECONDS = 3      # audio captured after clap pair
DEBOUNCE_SECONDS = 2.0  # ignore claps right after a trigger
SERVER_URL = "https://localhost:8340"
LOG_PATH = JARVIS_DIR / "data" / "wake_listener.log"


# ── Clap Detector ─────────────────────────────────────────────────────────────

class ClapDetector:
    """Stateful RMS-threshold clap pair detector."""

    def __init__(
        self,
        threshold: float = CLAP_THRESHOLD,
        clap_window: float = CLAP_WINDOW,
        debounce: float = DEBOUNCE_SECONDS,
    ) -> None:
        self.threshold = threshold
        self.clap_window = clap_window
        self.debounce = debounce
        self._last_clap: float | None = None
        self._last_trigger: float = 0.0

    def process_chunk(self, rms: float, now: float) -> bool:
        """Return True when a valid second clap is detected."""
        # Below threshold: not a clap
        if rms <= self.threshold:
            return False

        # In debounce window: ignore this clap (only if we've actually triggered before)
        if self._last_trigger > 0 and now - self._last_trigger < self.debounce:
            return False

        # We have a suprathreshold event and we're not in debounce
        # Check if this could be the second clap
        if self._last_clap is not None and (now - self._last_clap) < self.clap_window:
            # Valid pair detected
            self._last_clap = None
            self._last_trigger = now
            return True

        # This is either the first clap or the window expired
        self._last_clap = now
        return False

    def reset_debounce(self) -> None:
        self._last_trigger = 0.0


# ── Audio utilities ───────────────────────────────────────────────────────────

def phrase_matches(transcript: str) -> bool:
    """Return True if transcript contains both 'wake' and 'jarvis'."""
    t = transcript.lower()
    return "wake" in t and "jarvis" in t


def pcm_to_wav(pcm: np.ndarray, sample_rate: int) -> bytes:
    """Convert float32 PCM array to WAV bytes (16-bit mono, in memory)."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes((np.clip(pcm, -1.0, 1.0) * 32_767).astype(np.int16).tobytes())
    return buf.getvalue()


# ── Launch sequence ───────────────────────────────────────────────────────────

def is_server_running() -> bool:
    try:
        r = httpx.get(f"{SERVER_URL}/api/health", timeout=2.0, verify=False)
        return r.status_code == 200
    except Exception:
        return False


def start_server() -> None:
    logging.info("Starting JARVIS server...")
    subprocess.Popen(
        [sys.executable, "server.py"],
        cwd=str(JARVIS_DIR),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(8):
        time.sleep(1)
        if is_server_running():
            logging.info("Server is up")
            return
    logging.warning("Server did not come up within 8 s")


def open_app() -> None:
    result = subprocess.run(["open", "-a", "JARVIS"], capture_output=True)
    if result.returncode != 0:
        logging.info("Tauri app not found — opening browser")
        subprocess.run(["open", "http://localhost:5173"])


def _post_wake_signal() -> None:
    """POST /api/wake after a 2s delay so the frontend has time to load."""
    time.sleep(2)
    try:
        headers: dict[str, str] = {}
        wake_key = os.getenv("JARVIS_WAKE_KEY", "")
        if wake_key:
            headers["X-Jarvis-Wake-Key"] = wake_key
        httpx.post(f"{SERVER_URL}/api/wake", headers=headers, timeout=3.0, verify=False)
        logging.info("Wake signal sent to server")
    except Exception as exc:
        logging.warning(f"Could not send wake signal: {exc}")


def launch_jarvis() -> None:
    logging.info("Launching JARVIS...")
    if not is_server_running():
        start_server()
    open_app()
    threading.Thread(target=_post_wake_signal, daemon=True).start()


# ── Groq transcription ────────────────────────────────────────────────────────

_groq_key = os.getenv("GROQ_API_KEY")
groq_client: Groq | None = Groq(api_key=_groq_key) if _groq_key else None


def transcribe(pcm: np.ndarray) -> str:
    if not groq_client:
        logging.warning("No GROQ_API_KEY — treating clap pair as wake phrase match")
        return "wake up jarvis"
    wav_bytes = pcm_to_wav(pcm, SAMPLE_RATE)
    return groq_client.audio.transcriptions.create(
        file=("audio.wav", wav_bytes),
        model="whisper-large-v3-turbo",
        language="en",
        response_format="text",
    )


# ── Logging setup ─────────────────────────────────────────────────────────────

def setup_logging() -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    # FileHandler only — launchd already redirects stdout to the same log file,
    # so a StreamHandler would duplicate every line.
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [wake] %(levelname)s %(message)s",
        handlers=[logging.FileHandler(LOG_PATH)],
    )


# ── Main listen loop ──────────────────────────────────────────────────────────

def listen() -> None:
    detector = ClapDetector()
    recording = False
    recorded_chunks: list[np.ndarray] = []
    record_start = 0.0
    in_flight = False  # prevents double-spawn while Groq transcribes

    def _check_phrase(audio: np.ndarray) -> None:
        nonlocal in_flight
        try:
            transcript = transcribe(audio)
            logging.info(f"Transcript: {transcript!r}")
            if phrase_matches(transcript):
                logging.info("Wake phrase matched — launching JARVIS")
                launch_jarvis()
            else:
                logging.info("Phrase not matched — back to listening")
                detector.reset_debounce()
        except Exception as exc:
            logging.error(f"Phrase check failed: {exc}")
            detector.reset_debounce()
        finally:
            in_flight = False

    def _callback(indata: np.ndarray, frames: int, time_info, status) -> None:
        nonlocal recording, recorded_chunks, record_start, in_flight

        now = time.monotonic()
        samples = indata[:, 0].copy()

        if recording:
            recorded_chunks.append(samples)
            if now - record_start >= RECORD_SECONDS:
                recording = False
                audio = np.concatenate(recorded_chunks)
                recorded_chunks = []
                if not in_flight:
                    in_flight = True
                    threading.Thread(target=_check_phrase, args=(audio,), daemon=True).start()
                else:
                    logging.debug("Phrase check already in flight — skipping")
                    detector.reset_debounce()
            return

        rms = float(np.sqrt(np.mean(samples ** 2)))
        if detector.process_chunk(rms=rms, now=now):
            if in_flight:
                logging.debug("Clap pair detected but phrase check in flight — ignoring")
                detector.reset_debounce()
                return
            logging.info(f"Clap pair detected (RMS={rms:.3f}) — recording phrase...")
            recording = True
            record_start = now
            recorded_chunks = []

    logging.info(f"Wake listener active (threshold={CLAP_THRESHOLD}, rate={SAMPLE_RATE})")
    with sd.InputStream(
        samplerate=SAMPLE_RATE,
        channels=1,
        dtype="float32",
        blocksize=CHUNK_SIZE,
        callback=_callback,
    ):
        while True:
            time.sleep(0.1)
            # Watchdog: reset stuck recording state
            if recording and (time.monotonic() - record_start) > RECORD_SECONDS + 1.0:
                logging.warning("Recording watchdog triggered — resetting state")
                recording = False
                recorded_chunks = []
                in_flight = False
                detector.reset_debounce()


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    setup_logging()
    while True:
        try:
            listen()
        except Exception as exc:
            logging.error(f"Listener crashed: {exc} — restarting in 30 s")
            time.sleep(30)
