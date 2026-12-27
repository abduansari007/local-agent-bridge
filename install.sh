#!/bin/bash
# Local Agent Bridge installer (macOS).
#
# Installs the watcher into ~/agent-bridge/ and registers a launchd job
# that runs it every 5 minutes. Safe to re-run: an existing config.json
# is never overwritten unless you pass --force-config.
#
#   ./install.sh                install or update the watcher
#   ./install.sh --force-config also replace config.json with the example
#   ./install.sh --uninstall    remove the launchd job (files stay put)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="$HOME/agent-bridge"
LABEL="com.agent-bridge.watcher"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
FORCE_CONFIG=0

case "${1:-}" in
  --force-config) FORCE_CONFIG=1 ;;
  --uninstall)
    launchctl unload "$PLIST" 2>/dev/null || true
    rm -f "$PLIST"
    echo "launchd job removed. Files in $INSTALL_DIR were left in place."
    echo "AGENT-BRIDGE-UNINSTALLED"
    exit 0
    ;;
  "") ;;
  *) echo "unknown option: $1" >&2; exit 2 ;;
esac

mkdir -p "$INSTALL_DIR" "$HOME/Library/LaunchAgents"
cp "$SCRIPT_DIR/watcher.py" "$INSTALL_DIR/watcher.py"
chmod +x "$INSTALL_DIR/watcher.py"

if [ -f "$INSTALL_DIR/config.json" ] && [ "$FORCE_CONFIG" -eq 0 ]; then
  echo "Keeping existing $INSTALL_DIR/config.json"
  echo "(re-run with --force-config to replace it with the example)"
else
  cp "$SCRIPT_DIR/config.example.json" "$INSTALL_DIR/config.json"
  echo "Wrote $INSTALL_DIR/config.json — edit queue_path and project_roots"
  echo "before the first run."
fi

PYTHON_BIN="$(command -v python3 || echo /usr/bin/python3)"

cat > "$PLIST" <<PLIST_EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$PYTHON_BIN</string>
    <string>$INSTALL_DIR/watcher.py</string>
    <string>--config</string>
    <string>$INSTALL_DIR/config.json</string>
  </array>
  <key>StartInterval</key>
  <integer>300</integer>
  <key>RunAtLoad</key>
  <false/>
  <key>StandardOutPath</key>
  <string>$INSTALL_DIR/watcher.log</string>
  <key>StandardErrorPath</key>
  <string>$INSTALL_DIR/watcher.log</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key>
    <string>$HOME/.npm-global/bin:$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
  </dict>
</dict>
</plist>
PLIST_EOF

if [ "$(uname)" = "Darwin" ]; then
  launchctl unload "$PLIST" 2>/dev/null || true
  launchctl load "$PLIST"
  echo "launchd job loaded: $LABEL (runs every 5 minutes)"
else
  echo "Not macOS: plist written but not loaded. Schedule watcher.py"
  echo "every 5 minutes with your platform's scheduler instead."
fi

echo ""
echo "Watcher:  $INSTALL_DIR/watcher.py"
echo "Config:   $INSTALL_DIR/config.json"
echo "Log:      $INSTALL_DIR/watcher.log"
echo "Pause:    touch $INSTALL_DIR/STOP   (delete the file to resume)"
echo "Remove:   ./install.sh --uninstall"
echo "AGENT-BRIDGE-INSTALLED"
