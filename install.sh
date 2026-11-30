#!/usr/bin/env bash
# Install Well Being for this user: copies the app to ~/.local/share,
# adds it to the applications menu and starts it at login.
set -euo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="$HOME/.local/share/well-being/app"

mkdir -p "$DEST" "$HOME/.local/share/applications" "$HOME/.config/autostart"
rm -rf "$DEST/wellbeing" "$DEST/data"
cp -r "$SRC/wellbeing" "$SRC/data" "$SRC/well-being" "$DEST/"
find "$DEST" -name __pycache__ -type d -prune -exec rm -rf {} +
chmod +x "$DEST/well-being"

ICON="$DEST/data/well-being.svg"
entry() {
  cat <<DESK
[Desktop Entry]
Type=Application
Name=Well Being
Comment=Blue light filter, breaks and reminders
Exec="$DEST/well-being" $1
Icon=$ICON
Categories=Utility;
Terminal=false
DESK
}
entry "" > "$HOME/.local/share/applications/well-being.desktop"
entry "--hidden" > "$HOME/.config/autostart/well-being.desktop"
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

echo "Installed to $DEST"
echo "Find 'Well Being' in your menu. It will also start by itself when you log in."
