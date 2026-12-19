#!/bin/bash
# Set up money-dashboard on macOS or Linux: your private data folder, a daily refresh and a desktop launcher.
# Windows: run scripts\setup.ps1 instead.
# Safe to run again; it never overwrites your data.
#   MONEY_HOUR=7 MONEY_MINUTE=0    time of the daily refresh (default 07:00)
#   MONEY_BROWSER="Safari"         app that opens the dashboard (default: your default browser)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PY="$(command -v python3 || true)"
[ -n "$PY" ] || { echo "python3 not found. Install Python 3.9+ first."; exit 1; }

mkdir -p data logs
[ -f data/holdings.json ] || { cp examples/holdings.example.json data/holdings.json; echo "Created data/holdings.json (sample values: replace them)."; }
[ -f data/plan.json ] || { cp examples/plan.example.json data/plan.json; echo "Created data/plan.json (sample values: replace them)."; }
[ -f .private-patterns ] || cp scripts/private-patterns.example .private-patterns

if [ -d .git ]; then
  ln -sf ../../scripts/check-private.sh .git/hooks/pre-commit
  printf '#!/bin/bash\nexec "$(git rev-parse --show-toplevel)/scripts/check-private.sh" --msg "$1"\n' > .git/hooks/commit-msg
  chmod +x .git/hooks/commit-msg
  chmod +x scripts/check-private.sh
  echo "Installed the privacy pre-commit check."
fi

if [ "$(uname)" = "Linux" ]; then
  # Daily refresh with cron, and a launcher in the app menu and on the Desktop.
  LINE="${MONEY_MINUTE:-0} ${MONEY_HOUR:-7} * * * cd \"$ROOT\" && \"$PY\" tracker.py >> logs/daily.log 2>&1 # money-dashboard"
  { { crontab -l 2>/dev/null || true; } | { grep -v '# money-dashboard' || true; }; echo "$LINE"; } | crontab -
  echo "Daily refresh at ${MONEY_HOUR:-7}:$(printf %02d "${MONEY_MINUTE:-0}") via cron."
  DESK="[Desktop Entry]
Type=Application
Name=Money
Comment=Refresh prices and open your money dashboard
Exec=\"$PY\" \"$ROOT/tracker.py\" --no-notify --open
Path=$ROOT
Icon=$ROOT/docs/icon.png
Terminal=false
Categories=Office;Finance;"
  mkdir -p "$HOME/.local/share/applications"
  printf '%s\n' "$DESK" > "$HOME/.local/share/applications/money-dashboard.desktop"
  if [ -d "$HOME/Desktop" ]; then
    printf '%s\n' "$DESK" > "$HOME/Desktop/money-dashboard.desktop"
    chmod +x "$HOME/Desktop/money-dashboard.desktop"
  fi
  echo "Added a Money launcher to your app menu and Desktop."
  "$PY" tracker.py --no-notify >/dev/null && echo "First refresh done. Open Money, or: $PY tracker.py --open"
  exit 0
fi
if [ "$(uname)" != "Darwin" ]; then
  echo "Unsupported system for this script. On Windows run: powershell -ExecutionPolicy Bypass -File scripts\\setup.ps1"
  exit 0
fi

LABEL="com.money-dashboard.daily"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>$PY</string><string>$ROOT/tracker.py</string></array>
  <key>WorkingDirectory</key><string>$ROOT</string>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>${MONEY_HOUR:-7}</integer><key>Minute</key><integer>${MONEY_MINUTE:-0}</integer></dict>
  <key>StandardOutPath</key><string>$ROOT/logs/daily.log</string>
  <key>StandardErrorPath</key><string>$ROOT/logs/daily.log</string>
</dict></plist>
PL
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "Daily refresh at ${MONEY_HOUR:-7}:$(printf %02d "${MONEY_MINUTE:-0}") (runs on wake if the Mac was asleep)."

OPEN_CMD="open"
[ -n "${MONEY_BROWSER:-}" ] && OPEN_CMD="open -a \\\"${MONEY_BROWSER}\\\""
TMP="$(mktemp -t money-launcher).applescript"
cat > "$TMP" <<AS
-- Money: refresh prices, then open the dashboard.
try
	do shell script "cd \"$ROOT\" && \"$PY\" tracker.py --no-notify >> logs/app.log 2>&1"
on error
	display notification "Refresh failed; showing the last saved data." with title "Money"
end try
do shell script "$OPEN_CMD \"$ROOT/dashboard.html\""
AS
APP="$HOME/Desktop/Money.app"
[ -d "$APP" ] && mv "$APP" "$(mktemp -d)/"
osacompile -o "$APP" "$TMP"
cp docs/icon.icns "$APP/Contents/Resources/applet.icns" 2>/dev/null || true
touch "$APP"
echo "Added Money.app to your Desktop."

"$PY" tracker.py --no-notify >/dev/null && echo "First refresh done. Open Money.app, or: open dashboard.html"
