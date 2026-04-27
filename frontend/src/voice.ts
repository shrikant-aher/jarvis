// ── Web Speech API type declarations (not in lib.dom.d.ts by default) ────────

declare class SpeechRecognition extends EventTarget {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  start(): void;
  stop(): void;
  abort(): void;
  onresult: ((event: SpeechRecognitionEvent) => void) | null;
  onend: (() => void) | null;
  onerror: ((event: SpeechRecognitionErrorEvent) => void) | null;
}

interface SpeechRecognitionResult {
  readonly isFinal: boolean;
  readonly length: number;
  item(index: number): SpeechRecognitionAlternative;
  [index: number]: SpeechRecognitionAlternative;
}

interface SpeechRecognitionAlternative {
  readonly transcript: string;
  readonly confidence: number;
}

interface SpeechRecognitionResultList {
  readonly length: number;
  item(index: number): SpeechRecognitionResult;
  [index: number]: SpeechRecognitionResult;
}

interface SpeechRecognitionEvent extends Event {
  readonly resultIndex: number;
  readonly results: SpeechRecognitionResultList;
}

interface SpeechRecognitionErrorEvent extends Event {
  readonly error: string;
  readonly message: string;
}

// ── VoiceInput ──────────────────────────────────────────────────────────────

export interface VoiceInput {
  start(): void;
  pause(): void;
  resume(): void;
  onTranscript(handler: (text: string) => void): void;
  onError(handler: (msg: string) => void): void;
}

export function createVoiceInput(): VoiceInput {
  // In Tauri, webkitSpeechRecognition exists in WKWebView but always fails
  // with "not-allowed" — force MediaRecorder + VAD + Groq Whisper instead
  const isTauri = "__TAURI_INTERNALS__" in window || "__TAURI__" in window;

  if (!isTauri) {
    const SpeechRecognitionCtor =
      (window as unknown as { webkitSpeechRecognition?: new () => SpeechRecognition })
        .webkitSpeechRecognition ??
      (window as unknown as { SpeechRecognition?: new () => SpeechRecognition })
        .SpeechRecognition;

    if (SpeechRecognitionCtor) {
      return _createWebSpeechInput(SpeechRecognitionCtor);
    }
  }

  // Tauri / non-Chrome: MediaRecorder + VAD + Groq Whisper
  return _createMediaRecorderInput();
}

function _createWebSpeechInput(SpeechRecognition: new () => SpeechRecognition): VoiceInput {
  const recognition = new SpeechRecognition();
  recognition.continuous = true;
  recognition.interimResults = true;
  recognition.lang = "en-US";

  let shouldListen = false;
  let paused = false;
  const transcriptHandlers: Array<(t: string) => void> = [];
  const errorHandlers: Array<(msg: string) => void> = [];

  recognition.onresult = (event: SpeechRecognitionEvent) => {
    for (let i = event.resultIndex; i < event.results.length; i++) {
      if (event.results[i].isFinal) {
        const text = event.results[i][0].transcript.trim();
        if (text) transcriptHandlers.forEach((h) => h(text));
      }
    }
  };

  recognition.onend = () => {
    if (shouldListen && !paused) {
      try { recognition.start(); } catch { /* already started */ }
    }
  };

  recognition.onerror = (event: SpeechRecognitionErrorEvent) => {
    if (event.error === "not-allowed") {
      errorHandlers.forEach((h) => h("Microphone access denied. Check browser permissions."));
    }
  };

  return {
    start() {
      shouldListen = true;
      paused = false;
      try { recognition.start(); } catch { /* already running */ }
    },
    pause() {
      paused = true;
      // CRITICAL: use abort() not stop() — stop() flushes buffered audio
      // through the recognizer, causing JARVIS's own voice to be transcribed.
      try { recognition.abort(); } catch { /* already stopped */ }
    },
    resume() {
      paused = false;
      if (shouldListen) {
        try { recognition.start(); } catch { /* already running */ }
      }
    },
    onTranscript(handler) { transcriptHandlers.push(handler); },
    onError(handler) { errorHandlers.push(handler); },
  };
}

function _createMediaRecorderInput(): VoiceInput {
  const transcriptHandlers: Array<(t: string) => void> = [];
  const errorHandlers: Array<(msg: string) => void> = [];

  let shouldListen = false;
  let paused = false;
  let stream: MediaStream | null = null;
  let mediaRecorder: MediaRecorder | null = null;
  let audioChunks: Blob[] = [];
  let vadCtx: AudioContext | null = null;
  let analyser: AnalyserNode | null = null;
  let vadInterval: ReturnType<typeof setInterval> | null = null;

  let isRecording = false;
  let silenceStart = 0;
  let recordStart = 0;

  const RMS_THRESHOLD  = 0.012;  // voice activity threshold
  const SILENCE_MS     = 1200;   // ms of silence before we stop
  const MIN_RECORD_MS  = 400;    // discard very short bursts (noise)

  function getRMS(): number {
    if (!analyser) return 0;
    const buf = new Float32Array(analyser.fftSize);
    analyser.getFloatTimeDomainData(buf);
    let sum = 0;
    for (const v of buf) sum += v * v;
    return Math.sqrt(sum / buf.length);
  }

  // Pick best supported MIME type — WKWebView (Tauri) only supports mp4, not webm
  function pickMimeType(): string {
    const candidates = [
      "audio/webm;codecs=opus",
      "audio/webm",
      "audio/mp4;codecs=mp4a.40.2",
      "audio/mp4",
      "audio/ogg;codecs=opus",
    ];
    for (const t of candidates) {
      if (MediaRecorder.isTypeSupported(t)) return t;
    }
    return "";
  }

  function startRec() {
    if (!stream || isRecording) return;
    isRecording = true;
    recordStart = Date.now();
    audioChunks = [];
    const mimeType = pickMimeType();
    try {
      mediaRecorder = mimeType
        ? new MediaRecorder(stream, { mimeType })
        : new MediaRecorder(stream);
    } catch {
      errorHandlers.forEach((h) => h("MediaRecorder init failed."));
      isRecording = false;
      return;
    }
    const actualMime = mediaRecorder.mimeType || mimeType || "audio/webm";
    mediaRecorder.ondataavailable = (e) => {
      if (e.data.size > 0) audioChunks.push(e.data);
    };
    mediaRecorder.onstop = () => sendChunks(actualMime);
    mediaRecorder.start(100);
  }

  function stopRec() {
    if (!isRecording || !mediaRecorder) return;
    isRecording = false;
    try { mediaRecorder.stop(); } catch { /* already stopped */ }
  }

  // In Tauri production, fetch must go directly to the backend (no Vite proxy)
  const _tauriProd = ("__TAURI_INTERNALS__" in window || "__TAURI__" in window)
    && window.location.port !== "5173";
  const _apiBase = _tauriProd ? "http://localhost:8340" : "";

  async function sendChunks(mimeType: string) {
    const chunks = audioChunks.splice(0);
    if (chunks.length === 0) { resumeVAD(); return; }
    const blob = new Blob(chunks, { type: mimeType });
    try {
      const resp = await fetch(`${_apiBase}/api/transcribe`, {
        method: "POST",
        headers: { "Content-Type": mimeType },
        body: blob,
      });
      const data = await resp.json() as { text?: string };
      const text = data.text?.trim();
      if (text) transcriptHandlers.forEach((h) => h(text));
    } catch { /* ignore */ }
    resumeVAD();
  }

  function resumeVAD() {
    if (shouldListen && !paused) startVAD();
  }

  function startVAD() {
    stopVAD();
    silenceStart = Date.now();
    vadInterval = setInterval(() => {
      if (!shouldListen || paused) { stopVAD(); return; }
      const rms = getRMS();
      if (rms > RMS_THRESHOLD) {
        if (!isRecording) startRec();
        silenceStart = Date.now();
      } else if (isRecording) {
        const silenced = Date.now() - silenceStart > SILENCE_MS;
        const longEnough = Date.now() - recordStart > MIN_RECORD_MS;
        if (silenced && longEnough) { stopVAD(); stopRec(); }
      }
    }, 50);
  }

  function stopVAD() {
    if (vadInterval) { clearInterval(vadInterval); vadInterval = null; }
  }

  async function initStream() {
    if (stream) return true;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      vadCtx = new AudioContext();
      const src = vadCtx.createMediaStreamSource(stream);
      analyser = vadCtx.createAnalyser();
      analyser.fftSize = 1024;
      analyser.smoothingTimeConstant = 0.3;
      src.connect(analyser);
      return true;
    } catch {
      errorHandlers.forEach((h) => h("Microphone access denied."));
      return false;
    }
  }

  return {
    start() {
      shouldListen = true;
      paused = false;
      initStream().then((ok) => { if (ok && shouldListen && !paused) startVAD(); });
    },
    pause() {
      paused = true;
      stopVAD();
      if (isRecording) {
        isRecording = false;
        try { mediaRecorder?.stop(); } catch { /* */ }
        audioChunks = []; // discard — don't send while paused
      }
    },
    resume() {
      paused = false;
      if (!shouldListen) return;
      if (stream) startVAD();
      else initStream().then((ok) => { if (ok && shouldListen && !paused) startVAD(); });
    },
    onTranscript(handler) { transcriptHandlers.push(handler); },
    onError(handler) { errorHandlers.push(handler); },
  };
}


// ── AudioPlayer ──────────────────────────────────────────────────────────────

export interface AudioPlayer {
  enqueue(base64Mp3: string): void;
  stop(): void;
  getAnalyser(): AnalyserNode;
  onFinished(cb: () => void): void;
  ensureUnlocked(): void;
}

export function createAudioPlayer(): AudioPlayer {
  const audioCtx = new AudioContext();
  const analyser = audioCtx.createAnalyser();
  analyser.fftSize = 256;
  analyser.smoothingTimeConstant = 0.8;
  analyser.connect(audioCtx.destination);

  // Auto-resume immediately — works in Tauri, silently no-ops in suspended browsers
  audioCtx.resume().catch(() => {});

  let currentSource: AudioBufferSourceNode | null = null;
  const queue: AudioBuffer[] = [];
  let playing = false;
  const finishedHandlers: Array<() => void> = [];

  let unlockOverlay: HTMLDivElement | null = null;

  function showUnlockOverlay() {
    if (unlockOverlay) return;
    unlockOverlay = document.createElement("div");
    unlockOverlay.id = "audio-unlock-overlay";
    unlockOverlay.innerHTML = `
      <div class="unlock-inner">
        <div class="unlock-title">CLICK TO ENABLE AUDIO</div>
        <div class="unlock-sub">One click and I can speak, sir.</div>
      </div>`;
    Object.assign(unlockOverlay.style, {
      position: "fixed", inset: "0", zIndex: "999",
      display: "flex", alignItems: "center", justifyContent: "center",
      background: "rgba(5,5,8,0.92)", cursor: "pointer",
    });
    document.body.appendChild(unlockOverlay);
    unlockOverlay.addEventListener("click", () => {
      audioCtx.resume().then(() => {
        unlockOverlay?.remove();
        unlockOverlay = null;
        playNext();
      });
    });
  }

  function playNext() {
    if (playing || queue.length === 0) return;
    if (audioCtx.state === "suspended") {
      showUnlockOverlay();
      return;
    }
    playing = true;
    const buffer = queue.shift()!;
    const source = audioCtx.createBufferSource();
    source.buffer = buffer;
    source.connect(analyser);
    currentSource = source;
    source.onended = () => {
      playing = false;
      currentSource = null;
      if (queue.length > 0) {
        playNext();
      } else {
        finishedHandlers.forEach((h) => h());
      }
    };
    source.start();
  }

  return {
    enqueue(base64Mp3) {
      const binary = atob(base64Mp3);
      const bytes = new Uint8Array(binary.length);
      for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
      audioCtx.decodeAudioData(bytes.buffer).then((buffer) => {
        queue.push(buffer);
        playNext();
      }).catch(() => { /* ignore decode errors */ });
    },
    stop() {
      queue.length = 0;
      try { currentSource?.stop(); } catch { /* already stopped */ }
      currentSource = null;
      playing = false;
    },
    getAnalyser() { return analyser; },
    onFinished(cb) { finishedHandlers.push(cb); },
    ensureUnlocked() {
      audioCtx.resume().catch(() => {});
      if (audioCtx.state === "suspended") showUnlockOverlay();
    },
  };
}
