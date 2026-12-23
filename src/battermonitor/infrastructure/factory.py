"""Abstract Factory selecting the appropriate platform battery backend."""

from __future__ import annotations

import sys
from typing import Tuple

from battermonitor.domain.interfaces import BatteryReader, PowerController
from battermonitor.infrastructure.demo_backend import DemoBatteryBackend
from battermonitor.infrastructure.linux_backend import LinuxBatteryBackend
from battermonitor.infrastructure.windows_backend import WindowsBatteryBackend


def create_platform_backend(demo: bool = False) -> Tuple[BatteryReader, PowerController]:
    """Instantiate the OS-specific backend fulfilling BatteryReader & PowerController."""
    if demo:
        backend = DemoBatteryBackend()
        return backend, backend
    if sys.platform == "win32":
        backend = WindowsBatteryBackend()
        return backend, backend
    backend = LinuxBatteryBackend()
    return backend, backend
