#!/bin/bash
# Keep the agent running on this Mac: the chat page at http://127.0.0.1:8765, plus an
# automatic update every N hours (default 6) that notifies you about new jobs.
# It starts when you log in and restarts if it stops.
# Undo with: scripts/install_schedule.sh --remove
set -euo pipefail
HOURS="${1:-6}"
DIR="$(cd "$(dirname "$0")/.." && pwd)"
LABEL="com.local.uk-sponsor-jobs"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
if [[ "$HOURS" == "--remove" ]]; then
  rm -f "$PLIST"; echo "Removed: the agent no longer runs in the background."; exit 0
fi

mkdir -p "$HOME/Library/LaunchAgents" "$DIR/output"
cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array>
    <string>$DIR/.venv/bin/python</string><string>$DIR/run.py</string>
    <string>serve</string><string>--no-browser</string><string>--every</string><string>$HOURS</string>
  </array>
  <key>WorkingDirectory</key><string>$DIR</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>30</integer>
  <key>StandardOutPath</key><string>$DIR/output/agent.log</string>
  <key>StandardErrorPath</key><string>$DIR/output/agent.log</string>
</dict></plist>
PL
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "Running at http://127.0.0.1:8765 with an update every $HOURS h. Log: $DIR/output/agent.log"
