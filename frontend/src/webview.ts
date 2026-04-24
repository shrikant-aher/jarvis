let _currentUrl: string | null = null;
let _webviewOpen = false;

type WebviewWindowCtor = new (label: string, options: Record<string, unknown>) => { close(): Promise<void> };
type TauriApiModule = { WebviewWindow: WebviewWindowCtor };

async function _getTauriWebviewWindow(): Promise<WebviewWindowCtor | null> {
  try {
    const m = await import("@tauri-apps/api/webviewWindow") as TauriApiModule;
    return m.WebviewWindow;
  } catch {
    return null;
  }
}

let _webviewInstance: { close(): Promise<void> } | null = null;

export async function openWebView(url: string): Promise<void> {
  if (_webviewOpen && _currentUrl === url) return;
  await closeWebView();

  const WebviewWindow = await _getTauriWebviewWindow();
  if (!WebviewWindow) {
    // Fallback: open in browser tab (dev mode without Tauri)
    window.open(url, "_blank");
    return;
  }

  _currentUrl = url;
  _webviewOpen = true;

  _webviewInstance = new WebviewWindow("browser", {
    url,
    title: url,
    width: 800,
    height: 700,
    x: 910,
    y: 0,
    resizable: true,
    decorations: true,
  });
}

export async function closeWebView(): Promise<void> {
  if (_webviewInstance) {
    try { await _webviewInstance.close(); } catch { /* already closed */ }
    _webviewInstance = null;
  }
  _webviewOpen = false;
  _currentUrl = null;
}

export function isWebViewOpen(): boolean {
  return _webviewOpen;
}
