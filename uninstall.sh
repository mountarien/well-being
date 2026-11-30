#!/usr/bin/env bash
# Remove Well Being (your settings in ~/.config/well-being are kept).
set -euo pipefail
pkill -f "well-being/app/well-being" 2>/dev/null || true
rm -rf "$HOME/.local/share/well-being/app"
rm -f "$HOME/.local/share/applications/well-being.desktop" "$HOME/.config/autostart/well-being.desktop"
echo "Well Being removed. Settings kept in ~/.config/well-being"
