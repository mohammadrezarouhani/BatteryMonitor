#!/usr/bin/env bash
set -euo pipefail

APP_ID="battermonitor"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
INSTALL_HOME="$HOME/.local/share/battermonitor"
VENV_DIR="$INSTALL_HOME/venv"
BIN_DIR="$HOME/.local/bin"
APPS_DIR="$HOME/.local/share/applications"
ICONS_DIR="$HOME/.local/share/icons/hicolor/256x256/apps"

echo "==> Installing BatterMonitor for user '$USER'..."

if ! command -v python3 >/dev/null 2>&1; then
    echo "ERROR: python3 is required. Install it with your package manager (e.g. sudo apt install python3 python3-venv python3-tk)." >&2
    exit 1
fi

if ! python3 -c "import tkinter" >/dev/null 2>&1; then
    echo "ERROR: Python Tkinter module is missing." >&2
    echo "  Debian/Ubuntu: sudo apt install python3-tk" >&2
    echo "  Fedora:        sudo dnf install python3-tkinter" >&2
    echo "  Arch:          sudo pacman -S tk" >&2
    exit 1
fi

mkdir -p "$INSTALL_HOME" "$BIN_DIR" "$APPS_DIR" "$ICONS_DIR"

# Install into an isolated venv when available, fallback to user site-packages
if python3 -m venv "$VENV_DIR" >/dev/null 2>&1; then
    "$VENV_DIR/bin/pip" install --upgrade pip >/dev/null 2>&1 || true
    "$VENV_DIR/bin/pip" install "$PROJECT_ROOT"
    EXEC_CMD="$VENV_DIR/bin/battermonitor"
else
    python3 -m pip install --user --break-system-packages "$PROJECT_ROOT" 2>/dev/null || \
        python3 -m pip install --user "$PROJECT_ROOT"
    EXEC_CMD="$BIN_DIR/battermonitor"
fi

# Symlink CLI/GUI command into ~/.local/bin
ln -sfn "$EXEC_CMD" "$BIN_DIR/$APP_ID"

# Install icon
if [ -f "$PROJECT_ROOT/assets/battermonitor.png" ]; then
    cp -f "$PROJECT_ROOT/assets/battermonitor.png" "$ICONS_DIR/$APP_ID.png"
    cp -f "$PROJECT_ROOT/assets/battermonitor.png" "$HOME/.local/share/icons/$APP_ID.png"
    ICON_ENTRY="$HOME/.local/share/icons/$APP_ID.png"
else
    ICON_ENTRY="battery"
fi

# Create detached launcher desktop entry
cat > "$APPS_DIR/$APP_ID.desktop" << EOF
[Desktop Entry]
Version=1.0
Name=BatterMonitor
Comment=Battery diagnostics, health monitoring, and power automation
GenericName=Battery Monitor
Exec=$BIN_DIR/$APP_ID
Icon=$ICON_ENTRY
Terminal=false
Type=Application
Categories=Utility;System;Monitor;
StartupNotify=true
Keywords=battery;power;hibernate;shutdown;energy;
EOF

chmod 644 "$APPS_DIR/$APP_ID.desktop"

if [ -d "$HOME/Desktop" ]; then
    cp -f "$APPS_DIR/$APP_ID.desktop" "$HOME/Desktop/BatterMonitor.desktop"
    chmod +x "$HOME/Desktop/BatterMonitor.desktop"
    if command -v gio >/dev/null 2>&1; then
        gio set "$HOME/Desktop/BatterMonitor.desktop" metadata::trusted true 2>/dev/null || true
    fi
fi

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPS_DIR" 2>/dev/null || true
fi

echo ""
echo "✓ BatterMonitor installed successfully!"
echo "  • Run from terminal:  battermonitor"
echo "  • Launch from menu:   BatterMonitor"
echo "  • Desktop shortcut:   ~/Desktop/BatterMonitor.desktop"
echo "  • Demo mode:          battermonitor --demo"
