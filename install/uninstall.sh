#!/usr/bin/env bash
set -euo pipefail

echo "==> Uninstalling BatterMonitor..."
rm -rf "$HOME/.local/share/battermonitor"
rm -f "$HOME/.local/bin/battermonitor"
rm -f "$HOME/.local/share/applications/battermonitor.desktop"
rm -f "$HOME/Desktop/BatterMonitor.desktop"
rm -f "$HOME/.local/share/icons/battermonitor.png"
rm -f "$HOME/.local/share/icons/hicolor/256x256/apps/battermonitor.png"

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
fi

echo "✓ BatterMonitor removed. User settings in ~/.config/battermonitor/ were preserved."
