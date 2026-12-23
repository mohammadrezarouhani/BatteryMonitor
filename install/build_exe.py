"""Build standalone Linux or Windows executable via PyInstaller (optional).

Usage:
    pip install .[build]
    python install/build_exe.py
"""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    entry = ROOT / "src" / "battermonitor" / "__main__.py"
    icon = ROOT / "assets" / "battermonitor.png"
    sep = ";" if sys.platform == "win32" else ":"

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--onefile",
        "--name",
        "BatterMonitor",
        "--paths",
        str(ROOT / "src"),
        "--add-data",
        f"{ROOT / 'assets'}{sep}assets",
    ]
    if sys.platform == "win32" and icon.exists():
        # PyInstaller handles PNG on Linux; on Windows users may supply an .ico file
        ico = ROOT / "assets" / "battermonitor.ico"
        if ico.exists():
            cmd.extend(["--icon", str(ico)])
    elif icon.exists():
        cmd.extend(["--icon", str(icon)])

    cmd.append(str(entry))
    print("Running:", " ".join(cmd))
    return subprocess.call(cmd, cwd=str(ROOT))


if __name__ == "__main__":
    raise SystemExit(main())
