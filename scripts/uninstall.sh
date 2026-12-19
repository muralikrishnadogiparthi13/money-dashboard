#!/bin/bash
# Remove the daily job and the desktop app. Your data folder is left untouched.
LABEL="com.money-dashboard.daily"
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
APP="$HOME/Desktop/Money.app"
TRASH="$(mktemp -d)"
[ -f "$PLIST" ] && mv "$PLIST" "$TRASH/"
[ -d "$APP" ] && mv "$APP" "$TRASH/"
echo "Removed the daily job and Money.app (moved to $TRASH). Your data/ folder is still there."
