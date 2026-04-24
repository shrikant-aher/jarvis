export interface JarvisMessage {
  type: string;
  [key: string]: unknown;
}

export interface JarvisSocket {
  send(data: Record<string, unknown>): void;
  onMessage(handler: (msg: JarvisMessage) => void): void;
  onConnectionChange(handler: (connected: boolean) => void): void;
  close(): void;
  isConnected(): boolean;
}

export function createSocket(url: string): JarvisSocket {
  let ws: WebSocket | null = null;
  let connected = false;
  let reconnectDelay = 1000;
  let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  let intentionallyClosed = false;

  const messageHandlers: Array<(msg: JarvisMessage) => void> = [];
  const connectionHandlers: Array<(connected: boolean) => void> = [];

  function notifyConnection(state: boolean) {
    if (state !== connected) {
      connected = state;
      connectionHandlers.forEach((h) => h(state));
    }
  }

  function connect() {
    if (intentionallyClosed) return;
    ws = new WebSocket(url);

    ws.onopen = () => {
      console.log("[WS] Connected");
      reconnectDelay = 1000;
      notifyConnection(true);
    };

    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data) as JarvisMessage;
        messageHandlers.forEach((h) => h(msg));
      } catch {
        // ignore malformed messages
      }
    };

    ws.onclose = () => {
      notifyConnection(false);
      if (!intentionallyClosed) {
        console.log(`[WS] Disconnected — reconnecting in ${reconnectDelay}ms`);
        reconnectTimer = setTimeout(() => {
          reconnectDelay = Math.min(reconnectDelay * 2, 30_000);
          connect();
        }, reconnectDelay);
      }
    };

    ws.onerror = () => {
      ws?.close();
    };
  }

  connect();

  return {
    send(data) {
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify(data));
      }
    },
    onMessage(handler) {
      messageHandlers.push(handler);
    },
    onConnectionChange(handler) {
      connectionHandlers.push(handler);
    },
    close() {
      intentionallyClosed = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      ws?.close();
    },
    isConnected() {
      return connected;
    },
  };
}
