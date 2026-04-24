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
  pause(): void;   // uses abort() — critical, do NOT use stop()
  resume(): void;
  onTranscript(handler: (text: string) => void): void;
  onError(handler: (msg: string) => void): void;
}

export function createVoiceInput(): VoiceInput {
  const SpeechRecognition =
    (window as unknown as { webkitSpeechRecognition?: new () => SpeechRecognition })
      .webkitSpeechRecognition ??
    (window as unknown as { SpeechRecognition?: new () => SpeechRecognition })
      .SpeechRecognition;

  if (!SpeechRecognition) {
    return {
      start() {},
      pause() {},
      resume() {},
      onTranscript() {},
      onError(h) { h("Speech recognition not supported. Use Chrome."); },
    };
  }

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
    // "no-speech" and "aborted" are expected — ignore them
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
      // abort() discards buffered audio immediately.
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

  let currentSource: AudioBufferSourceNode | null = null;
  const queue: AudioBuffer[] = [];
  let playing = false;
  const finishedHandlers: Array<() => void> = [];

  // Auto-unlock overlay
  let unlockOverlay: HTMLDivElement | null = null;

  function showUnlockOverlay() {
    if (unlockOverlay) return;
    unlockOverlay = document.createElement("div");
    unlockOverlay.id = "audio-unlock-overlay";
    unlockOverlay.innerHTML = `
      <div class="unlock-inner">
        <div class="unlock-title">CLICK TO ENABLE AUDIO</div>
        <div class="unlock-sub">Chrome requires one click before I can speak, sir.</div>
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
      // Decode base64 → ArrayBuffer → AudioBuffer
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
      if (audioCtx.state === "suspended") showUnlockOverlay();
    },
  };
}
