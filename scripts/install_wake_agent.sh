#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
JARVIS_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

# Prefer venv python (has sounddevice, groq, etc.)
if [ -f "$JARVIS_DIR/.venv/bin/python" ]; then
    PYTHON="$JARVIS_DIR/.venv/bin/python"
elif [ -f "$JARVIS_DIR/venv/bin/python" ]; then
    PYTHON="$JARVIS_DIR/venv/bin/python"
else
    PYTHON="$(which python3)"
fi

PLIST_SRC="$SCRIPT_DIR/com.jarvis.wake.plist"
PLIST_DST="$HOME/Library/LaunchAgents/com.jarvis.wake.plist"

echo "Python:    $PYTHON"
echo "JARVIS:    $JARVIS_DIR"
echo "Installing to $PLIST_DST"

# Ensure required directories exist
mkdir -p "$HOME/Library/LaunchAgents"
mkdir -p "$JARVIS_DIR/data"

sed \
    -e "s|__PYTHON__|$PYTHON|g" \
    -e "s|__JARVIS_DIR__|$JARVIS_DIR|g" \
    "$PLIST_SRC" > "$PLIST_DST"

# Unload existing agent if running
launchctl unload "$PLIST_DST" 2>/dev/null || true

launchctl load "$PLIST_DST"

echo ""
echo "Wake listener installed and started."
echo ""
echo "  Status:  launchctl list | grep jarvis"
echo "  Logs:    tail -f $JARVIS_DIR/data/wake_listener.log"
echo "  Stop:    launchctl unload $PLIST_DST"
echo "  Restart: launchctl unload $PLIST_DST && launchctl load $PLIST_DST"
