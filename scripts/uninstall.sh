#!/bin/bash
# Remove the daily job and the desktop launcher (macOS or Linux). Your data folder is left untouched.
if [ "$(uname)" = "Linux" ]; then
  { crontab -l 2>/dev/null || true; } | { grep -v '# money-dashboard' || true; } | crontab -
  TRASH="$(mktemp -d)"
  for f in "$HOME/.local/share/applications/money-dashboard.desktop" "$HOME/Desktop/money-dashboard.desktop"; do
    [ -f "$f" ] && mv "$f" "$TRASH/"
  done
  echo "Removed the cron job and launchers (moved to $TRASH). Your data/ folder is still there."
  exit 0
fi
LABEL="com.money-dashboard.daily"
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
APP="$HOME/Desktop/Money.app"
TRASH="$(mktemp -d)"
[ -f "$PLIST" ] && mv "$PLIST" "$TRASH/"
[ -d "$APP" ] && mv "$APP" "$TRASH/"
echo "Removed the daily job and Money.app (moved to $TRASH). Your data/ folder is still there."
