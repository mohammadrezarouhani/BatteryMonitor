# BatterMonitor

A modern, lightweight, cross-platform **battery diagnostics, health monitoring, and power automation** desktop application built with **Python & Tkinter** — with **zero mandatory third-party runtime dependencies**.

Works natively on **Linux** and **Windows**, and ships with one-step installers for both platforms.

---

## Features

### Complete Battery Diagnostics
- Live **charge percentage**, **AC / charging status**, and **estimated time remaining / time to full**
- **Battery health & wear level** (Full-Charge Capacity vs. Design Capacity with visual bar)
- **Electrical telemetry**: power draw / charge rate (W), current (A), live voltage & minimum design voltage (V), temperature (°C, when reported by hardware), capacity level
- **Hardware identity**: device name, manufacturer, model, serial number, technology/chemistry, cycle count
- **Raw sensor field inspector** with **Copy Report** and **Export JSON Report**
- Live **Telemetry Chart** toggling between `Charge %` and `Power (W)`

### Power Modes & Battery Restrictions
- **Quick Power Mode Switcher**: switch between **Power Saver**, **Balanced**, and **Performance** (`powerprofilesctl` / `tlp` on Linux, `powercfg` on Windows) — automatically remembers your previous mode for **On Battery** and **Plugged In (AC)** and restores it when you unplug or plug in
- **Configurable Automation Rules**:
  - **Hibernate** at a chosen battery percentage (e.g., `20%`)
  - **Shut Down** at a chosen battery percentage (e.g., `15%` or `20%`)
  - **Suspend / Sleep** on critical battery
  - **Auto-Switch Power Mode** when discharging below a threshold or unplugging AC
  - **Desktop Notifications** for low/high battery alerts
- **Hardware Charge Limit Control** (automatically enabled when supported by firmware via `charge_control_end_threshold` on Linux; clearly explained when unsupported)
- **Safety Built In**:
  - Cancellable **countdown safety dialog** before Shutdown / Hibernate / Suspend
  - **Hysteresis buffer** and **cooldown timer** to prevent repeated triggers
  - **Dry-Run Mode** and per-rule **Test** button for safe rule verification
  - Opt-in defaults (destructive rules start disabled until you explicitly enable them)
  - Honest OS capability detection (e.g., warns you clearly if Linux hibernation/swap is not enabled in `/sys/power/state`)

### Modern UI & Performance
- Clean **Slate Dark** and **Crisp Light** themes (`Ctrl+T` to toggle)
- Custom Canvas **Circular Gauge**, **Live Area/Line Chart**, **Horizontal Capacity Bar**, **Toggle Switches**, and **Pill Badges**
- Adaptive background polling (slower when full on AC, faster when battery is low)
- Bounded ring-buffer telemetry history (`deque`) for constant low memory usage
- Dirty-checking before Canvas/Label updates to minimize CPU overhead
- Non-blocking background threads with thread-safe queue marshaling to Tkinter

---

## Architecture (SOLID & Design Patterns)

```text
src/battermonitor/
├── domain/                 # Pure dataclasses, enums, EventBus (Observer), Protocols (ISP/DIP)
├── infrastructure/         # OS backends (Adapter/Strategy), Abstract Factory, atomic JSON Repository, Notifier
├── services/               # TelemetryService, RuleEngine, ActionExecutor (Command pattern)
├── ui/                     # Theme system, custom Canvas widgets, views, CountdownDialog, MainWindow
└── app.py                  # Composition root (Dependency Injection) & CLI entry point
```

- **SOLID principles** throughout: separated domain contracts, pluggable OS adapters, command registry for rule actions, and UI views completely decoupled from sysfs/subprocess calls.
- **Zero external runtime deps**: pure Python 3.9+ stdlib + Tkinter (`tkinter`).

---

## Quick Start (Run Without Installing)

```bash
# Linux / macOS
PYTHONPATH=src python3 -m battermonitor

# Simulate battery telemetry (great for desktops or testing rules safely)
PYTHONPATH=src python3 -m battermonitor --demo --dry-run

# Print live JSON report from the terminal
PYTHONPATH=src python3 -m battermonitor --cli-report
```

---

## Installation

### Linux (Debian / Ubuntu / Fedora / Arch)

Ensure Python 3 and Tkinter are installed:

```bash
# Debian / Ubuntu
sudo apt install python3 python3-venv python3-tk

# Fedora
sudo dnf install python3 python3-tkinter

# Arch Linux
sudo pacman -S python tk
```

Then run the one-step installer:

```bash
bash install/install.sh
```

This installs BatterMonitor into `~/.local/share/battermonitor/venv`, links `battermonitor` into `~/.local/bin`, adds an Application Menu launcher (`BatterMonitor`), and creates a trusted Desktop shortcut (`~/Desktop/BatterMonitor.desktop`).

To uninstall:

```bash
bash install/uninstall.sh
```

### Windows (10 / 11)

1. Install **Python 3.9+** from [python.org](https://www.python.org/downloads/) (keep **"tcl/tk and IDLE"** and **"Add python.exe to PATH"** checked).
2. Double-click or run in Command Prompt / PowerShell:

```bat
install\install.bat
```

This installs `battermonitor` via `pip` and creates a **BatterMonitor** shortcut on your Desktop.

To uninstall:

```bat
install\uninstall.bat
```

### Optional: Standalone Executable (PyInstaller)

Build a single-file GUI executable on either Linux or Windows:

```bash
pip install ".[build]"
python install/build_exe.py
```

The built binary will be placed in `dist/`.

---

## CLI Options

| Flag | Description |
| --- | --- |
| `--demo` | Use simulated battery telemetry |
| `--dry-run` | Log triggered rules without running suspend/hibernate/shutdown |
| `--cli-report` | Print battery & OS capabilities as JSON and exit |
| `--version` | Display version and exit |

## Keyboard Shortcuts

| Shortcut | Action |
| --- | --- |
| `Ctrl+1` | Overview |
| `Ctrl+2` | Battery Details |
| `Ctrl+3` | Rules & Modes |
| `Ctrl+4` | Settings |
| `Ctrl+R` | Refresh telemetry & capabilities |
| `Ctrl+T` | Toggle Dark / Light theme |

---

## Notes on Hibernation & Permissions

- **Linux hibernation:** Requires swap space and a kernel `resume=` parameter so `disk` appears in `/sys/power/state`. If your kernel only exposes `freeze mem`, BatterMonitor clearly shows hibernation as unavailable and recommends using a **Shut Down** or **Suspend** rule instead.
- **Linux charge limits:** Only available on laptops whose kernel driver exposes `/sys/class/power_supply/BAT*/charge_control_end_threshold` (e.g., many ThinkPad, ASUS, and Dell models). Writing this file may prompt for authorization via `pkexec`.
- **Windows hibernation:** If disabled, enable it from an Administrator terminal with `powercfg /hibernate on`.

## Configuration Location

- **Linux:** `~/.config/battermonitor/settings.json`
- **Windows:** `%APPDATA%\BatterMonitor\settings.json`

---

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT
