#!/bin/bash
# Setup daily Oura–Notion sync via launchd (runs at 8:00 AM every day)
# Run: ./setup_daily_sync.sh

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$SCRIPT_DIR"
PLIST_NAME="com.oura-notion-sync"
LAUNCH_AGENTS="$HOME/Library/LaunchAgents"
PLIST_DEST="$LAUNCH_AGENTS/${PLIST_NAME}.plist"

# Create plist with actual project path
sed "s|PLACEHOLDER_PROJECT_PATH|$PROJECT_DIR|g" "$PROJECT_DIR/com.oura-notion-sync.plist" > "$PLIST_DEST"

# Load the job
launchctl unload "$PLIST_DEST" 2>/dev/null || true
launchctl load "$PLIST_DEST"

echo "✓ Daily sync scheduled (runs at 8:00 AM every day)"
echo ""
echo "To change the time: edit $PLIST_DEST"
echo "  Hour: 0-23 (8 = 8 AM)"
echo "  Minute: 0-59"
echo ""
echo "Useful commands:"
echo "  Stop:  launchctl unload $PLIST_DEST"
echo "  Start: launchctl load $PLIST_DEST"
echo "  Logs:  cat $PROJECT_DIR/sync.log"
