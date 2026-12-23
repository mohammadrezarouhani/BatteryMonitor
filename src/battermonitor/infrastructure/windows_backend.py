"""Windows battery & power backend using Win32 ctypes, PowerShell CIM, and powercfg."""

from __future__ import annotations

import ctypes
import json
import subprocess
from typing import Optional

from battermonitor.domain.models import (
    ActionResult,
    BatteryInfo,
    BatteryStatus,
    PowerProfile,
    SystemCapabilities,
)

# Standard Windows power scheme GUIDs
_WIN_SCHEME_GUIDS: dict[PowerProfile, str] = {
    PowerProfile.POWER_SAVER: "a1841308-3541-4fab-bc81-f71556f20b4a",
    PowerProfile.BALANCED: "381b4222-f694-41f0-9685-ff5bb260df2e",
    PowerProfile.PERFORMANCE: "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c",
}
_GUID_TO_PROFILE = {v.lower(): k for k, v in _WIN_SCHEME_GUIDS.items()}


class _SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_ubyte),
        ("BatteryFlag", ctypes.c_ubyte),
        ("BatteryLifePercent", ctypes.c_ubyte),
        ("SystemStatusFlag", ctypes.c_ubyte),
        ("BatteryLifeTime", ctypes.c_ulong),
        ("BatteryFullLifeTime", ctypes.c_ulong),
    ]


def _run_cmd(cmd: list[str], timeout: float = 5.0) -> tuple[int, str, str]:
    try:
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            creationflags=creationflags,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, "", str(exc)


class WindowsBatteryBackend:
    """Native Windows backend requiring zero third-party packages."""

    def __init__(self) -> None:
        self._capabilities_cache: Optional[SystemCapabilities] = None
        self._static_info: dict[str, str | float | int | None] = {}
        self._static_loaded = False
        self._last_profile = PowerProfile.UNKNOWN

    def _load_static_cim(self) -> None:
        self._static_loaded = True
        script = (
            "$b = Get-CimInstance -ClassName Win32_Battery -ErrorAction SilentlyContinue | Select-Object -First 1;"
            "$s = Get-CimInstance -Namespace root/WMI -ClassName BatteryStaticData -ErrorAction SilentlyContinue | Select-Object -First 1;"
            "$f = Get-CimInstance -Namespace root/WMI -ClassName BatteryFullChargedCapacity -ErrorAction SilentlyContinue | Select-Object -First 1;"
            "$c = Get-CimInstance -Namespace root/WMI -ClassName BatteryCycleCount -ErrorAction SilentlyContinue | Select-Object -First 1;"
            "[PSCustomObject]@{"
            " Name=$b.Name; DeviceID=$b.DeviceID; DesignVoltage=$b.DesignVoltage;"
            " Chemistry=$b.Chemistry; Manufacturer=$s.ManufactureName;"
            " Serial=$s.SerialNumber; DesignedCapacity=$s.DesignedCapacity;"
            " FullCapacity=$f.FullChargedCapacity; CycleCount=$c.CycleCount"
            "} | ConvertTo-Json -Compress"
        )
        rc, out, _ = _run_cmd(["powershell", "-NoProfile", "-Command", script], timeout=6.0)
        if rc != 0 or not out:
            return
        try:
            data = json.loads(out)
        except json.JSONDecodeError:
            return
        if isinstance(data, dict):
            self._static_info = data

    def _read_power_status_struct(self) -> Optional[_SYSTEM_POWER_STATUS]:
        try:
            status = _SYSTEM_POWER_STATUS()
            ok = ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status))  # type: ignore[attr-defined]
            return status if ok else None
        except (AttributeError, OSError):
            return None

    def read_battery(self) -> BatteryInfo:
        if not self._static_loaded:
            self._load_static_cim()

        st = self._read_power_status_struct()
        if st is None:
            return BatteryInfo(present=False, source="Windows API (unavailable)")

        present = (st.BatteryFlag & 128) == 0 and st.BatteryFlag != 255
        ac_online = None if st.ACLineStatus == 255 else (st.ACLineStatus == 1)
        pct = None if st.BatteryLifePercent == 255 else float(st.BatteryLifePercent)
        charging = (st.BatteryFlag & 8) != 0

        if not present:
            status = BatteryStatus.UNKNOWN
        elif charging:
            status = BatteryStatus.CHARGING
        elif pct is not None and pct >= 99.0 and ac_online:
            status = BatteryStatus.FULL
        elif ac_online:
            status = BatteryStatus.NOT_CHARGING
        else:
            status = BatteryStatus.DISCHARGING

        time_to_empty_min = None
        if st.BatteryLifeTime not in (0, 0xFFFFFFFF) and status == BatteryStatus.DISCHARGING:
            time_to_empty_min = st.BatteryLifeTime / 60.0

        design_mwh = self._static_info.get("DesignedCapacity")
        full_mwh = self._static_info.get("FullCapacity")
        design_wh = float(design_mwh) / 1000.0 if isinstance(design_mwh, (int, float)) and design_mwh > 0 else None
        full_wh = float(full_mwh) / 1000.0 if isinstance(full_mwh, (int, float)) and full_mwh > 0 else None
        energy_now_wh = (full_wh * (pct / 100.0)) if (full_wh is not None and pct is not None) else None

        health_pct = None
        wear_pct = None
        if full_wh is not None and design_wh and design_wh > 0:
            health_pct = max(0.0, min(100.0, (full_wh / design_wh) * 100.0))
            wear_pct = max(0.0, 100.0 - health_pct)

        design_mv = self._static_info.get("DesignVoltage")
        voltage_v = float(design_mv) / 1000.0 if isinstance(design_mv, (int, float)) and design_mv > 0 else None
        cycles_raw = self._static_info.get("CycleCount")
        cycles = int(cycles_raw) if isinstance(cycles_raw, (int, float)) else None

        if self._last_profile == PowerProfile.UNKNOWN:
            self._last_profile = self.get_power_profile()

        raw_fields = {
            "ACLineStatus": str(st.ACLineStatus),
            "BatteryFlag": str(st.BatteryFlag),
            "BatteryLifePercent": str(st.BatteryLifePercent),
            "BatteryLifeTimeSec": str(st.BatteryLifeTime),
        }
        for k, v in self._static_info.items():
            if v is not None:
                raw_fields[k] = str(v)

        return BatteryInfo(
            present=present,
            device_name=str(self._static_info.get("DeviceID") or "BAT0"),
            percentage=pct,
            status=status,
            ac_online=ac_online,
            energy_now_wh=energy_now_wh,
            energy_full_wh=full_wh,
            energy_full_design_wh=design_wh,
            voltage_min_design_v=voltage_v,
            cycle_count=cycles,
            health_percent=health_pct,
            wear_percent=wear_pct,
            time_to_empty_min=time_to_empty_min,
            manufacturer=str(self._static_info.get("Manufacturer") or "Unknown"),
            model_name=str(self._static_info.get("Name") or "Unknown"),
            serial_number=str(self._static_info.get("Serial") or "Unknown"),
            technology="Li-ion",
            power_profile=self._last_profile,
            source="Windows GetSystemPowerStatus + WMI",
            raw_fields=raw_fields,
        )

    def get_capabilities(self, refresh: bool = False) -> SystemCapabilities:
        if self._capabilities_cache is not None and not refresh:
            return self._capabilities_cache
        if refresh:
            self._static_loaded = False
            self._last_profile = self.get_power_profile()

        info = self.read_battery()
        rc, out, _ = _run_cmd(["powercfg", "/a"], timeout=4.0)
        can_hibernate = rc == 0 and "hibernate" in out.lower() and "not available" not in out.lower()
        hibernate_note = (
            "Supported via Windows hibernation."
            if can_hibernate
            else "Enable with 'powercfg /hibernate on' (Administrator)."
        )

        self._capabilities_cache = SystemCapabilities(
            os_name="Windows",
            battery_present=info.present,
            can_set_power_profile=True,
            available_profiles=(PowerProfile.POWER_SAVER, PowerProfile.BALANCED, PowerProfile.PERFORMANCE),
            profile_backend="powercfg",
            can_suspend=True,
            can_hibernate=can_hibernate,
            hibernate_note=hibernate_note,
            can_shutdown=True,
            can_set_charge_threshold=False,
            charge_threshold_note="Managed by OEM utility on Windows (e.g. Lenovo Vantage / Dell Power Manager).",
            can_notify=True,
        )
        return self._capabilities_cache

    def get_power_profile(self) -> PowerProfile:
        rc, out, _ = _run_cmd(["powercfg", "/getactivescheme"], timeout=3.0)
        if rc == 0 and out:
            low = out.lower()
            for guid, prof in _GUID_TO_PROFILE.items():
                if guid in low:
                    self._last_profile = prof
                    return prof
            if "saver" in low:
                self._last_profile = PowerProfile.POWER_SAVER
                return PowerProfile.POWER_SAVER
            if "performance" in low:
                self._last_profile = PowerProfile.PERFORMANCE
                return PowerProfile.PERFORMANCE
            if "balanced" in low:
                self._last_profile = PowerProfile.BALANCED
                return PowerProfile.BALANCED
        return self._last_profile

    def set_power_profile(self, profile: PowerProfile) -> ActionResult:
        guid = _WIN_SCHEME_GUIDS.get(profile)
        if not guid:
            return ActionResult(False, "Unsupported Windows power scheme.")
        rc, _, err = _run_cmd(["powercfg", "/setactive", guid], timeout=5.0)
        if rc == 0:
            self._last_profile = profile
            return ActionResult(True, f"Power plan switched to {profile.label}.")
        return ActionResult(False, f"powercfg failed: {err or 'scheme may not exist on this system'}")

    def set_charge_threshold(self, end_percent: int, start_percent: int | None = None) -> ActionResult:
        return ActionResult(False, "Charge limits are not directly exposed by standard Windows APIs.")

    def suspend(self) -> ActionResult:
        rc, _, err = _run_cmd(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"], timeout=5.0)
        return ActionResult(rc == 0, "System sleep requested." if rc == 0 else f"Sleep failed: {err}")

    def hibernate(self) -> ActionResult:
        rc, _, err = _run_cmd(["shutdown", "/h"], timeout=5.0)
        return ActionResult(rc == 0, "System hibernation initiated." if rc == 0 else f"Hibernate failed: {err}")

    def shutdown(self) -> ActionResult:
        rc, _, err = _run_cmd(["shutdown", "/s", "/t", "0"], timeout=5.0)
        return ActionResult(rc == 0, "System shutdown initiated." if rc == 0 else f"Shutdown failed: {err}")
