"""Cross-platform desktop notification adapter."""

from __future__ import annotations

import shutil
import subprocess
import sys

from battermonitor.domain.models import ActionResult


class SystemNotificationService:
    """Sends native desktop notifications using notify-send (Linux) or PowerShell (Windows)."""

    def notify(self, title: str, message: str, urgency: str = "normal") -> ActionResult:
        if sys.platform.startswith("linux"):
            if shutil.which("notify-send"):
                level = urgency if urgency in {"low", "normal", "critical"} else "normal"
                try:
                    proc = subprocess.run(
                        ["notify-send", "-a", "BatterMonitor", "-u", level, title, message],
                        capture_output=True,
                        text=True,
                        timeout=3.0,
                        check=False,
                    )
                    if proc.returncode == 0:
                        return ActionResult(True, f"Notification sent: {title}")
                    return ActionResult(False, f"notify-send failed: {proc.stderr.strip()}")
                except (OSError, subprocess.TimeoutExpired) as exc:
                    return ActionResult(False, f"Notification error: {exc}")
            return ActionResult(False, "notify-send not installed.")

        if sys.platform == "win32":
            safe_title = title.replace("'", "''")
            safe_msg = message.replace("'", "''")
            script = (
                "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
                "$t = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
                f"$t.GetElementsByTagName('text').Item(0).AppendChild($t.CreateTextNode('{safe_title}')) > $null;"
                f"$t.GetElementsByTagName('text').Item(1).AppendChild($t.CreateTextNode('{safe_msg}')) > $null;"
                "$n = [Windows.UI.Notifications.ToastNotification]::new($t);"
                "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('BatterMonitor').Show($n)"
            )
            try:
                creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                proc = subprocess.run(
                    ["powershell", "-NoProfile", "-Command", script],
                    capture_output=True,
                    text=True,
                    timeout=4.0,
                    check=False,
                    creationflags=creationflags,
                )
                return ActionResult(proc.returncode == 0, f"Notification sent: {title}")
            except (OSError, subprocess.TimeoutExpired) as exc:
                return ActionResult(False, f"Notification error: {exc}")

        return ActionResult(False, "Desktop notifications unavailable on this platform.")
