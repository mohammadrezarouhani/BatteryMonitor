"""Linux battery & power backend using sysfs, powerprofilesctl/tlp, and systemd."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
from typing import Optional

from battermonitor.domain.models import (
    ActionResult,
    BatteryInfo,
    BatteryStatus,
    PowerProfile,
    SystemCapabilities,
)


def _read_text(path: Path) -> Optional[str]:
    try:
        value = path.read_text(encoding="utf-8", errors="ignore").strip()
        return value if value != "" else None
    except OSError:
        return None


def _read_float(path: Path) -> Optional[float]:
    raw = _read_text(path)
    if raw is None:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def _read_int(path: Path) -> Optional[int]:
    val = _read_float(path)
    return int(round(val)) if val is not None else None


def _run_cmd(cmd: list[str], timeout: float = 4.0) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, "", str(exc)


class LinuxBatteryBackend:
    """Reads Linux ``/sys/class/power_supply`` and controls power via native tools."""

    def __init__(
        self,
        power_supply_root: Path | None = None,
        power_state_path: Path | None = None,
    ) -> None:
        self._root = power_supply_root or Path("/sys/class/power_supply")
        self._power_state_path = power_state_path or Path("/sys/power/state")
        self._battery_dir: Optional[Path] = None
        self._ac_dirs: list[Path] = []
        self._capabilities_cache: Optional[SystemCapabilities] = None
        self._last_profile: PowerProfile = PowerProfile.UNKNOWN
        self._discover_supplies()

    def _discover_supplies(self) -> None:
        self._battery_dir = None
        self._ac_dirs = []
        if not self._root.exists():
            return
        candidates: list[Path] = []
        for entry in sorted(self._root.iterdir()):
            supply_type = _read_text(entry / "type")
            if supply_type == "Battery":
                scope = _read_text(entry / "scope")
                if scope and scope.lower() == "device":
                    continue
                candidates.append(entry)
            elif supply_type in {"Mains", "USB", "USB_PD"}:
                self._ac_dirs.append(entry)
        if candidates:
            # Prefer present batteries (e.g. BAT0 / BAT1)
            for cand in candidates:
                if _read_text(cand / "present") != "0":
                    self._battery_dir = cand
                    break
            if self._battery_dir is None:
                self._battery_dir = candidates[0]

    def _is_ac_online(self) -> Optional[bool]:
        if not self._ac_dirs:
            return None
        saw_any = False
        for ac in self._ac_dirs:
            val = _read_text(ac / "online")
            if val is not None:
                saw_any = True
                if val == "1":
                    return True
        return False if saw_any else None

    def _parse_status(self, raw: Optional[str]) -> BatteryStatus:
        if not raw:
            return BatteryStatus.UNKNOWN
        normalized = raw.strip().lower()
        mapping = {
            "charging": BatteryStatus.CHARGING,
            "discharging": BatteryStatus.DISCHARGING,
            "full": BatteryStatus.FULL,
            "not charging": BatteryStatus.NOT_CHARGING,
        }
        return mapping.get(normalized, BatteryStatus.UNKNOWN)

    def _read_upower_extras(self) -> dict[str, str]:
        if not shutil.which("upower") or self._battery_dir is None:
            return {}
        rc, out, _ = _run_cmd(["upower", "-e"], timeout=2.5)
        if rc != 0:
            return {}
        bat_name = self._battery_dir.name
        target = next((line.strip() for line in out.splitlines() if bat_name in line), None)
        if not target:
            return {}
        rc, detail, _ = _run_cmd(["upower", "-i", target], timeout=2.5)
        if rc != 0:
            return {}
        parsed: dict[str, str] = {}
        for line in detail.splitlines():
            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            parsed[k.strip().lower()] = v.strip()
        return parsed

    def read_battery(self) -> BatteryInfo:
        if self._battery_dir is None or not self._battery_dir.exists():
            self._discover_supplies()

        if self._battery_dir is None:
            return BatteryInfo(
                present=False,
                device_name="None",
                ac_online=self._is_ac_online(),
                power_profile=self._last_profile,
                source="Linux sysfs (no battery detected)",
            )

        b = self._battery_dir
        raw_fields: dict[str, str] = {}
        for child in sorted(b.iterdir()):
            if child.is_file() and child.name != "uevent":
                val = _read_text(child)
                if val is not None:
                    raw_fields[child.name] = val

        present = _read_text(b / "present") != "0"
        status = self._parse_status(_read_text(b / "status"))
        ac_online = self._is_ac_online()

        voltage_now_uv = _read_float(b / "voltage_now")
        voltage_min_uv = _read_float(b / "voltage_min_design")
        voltage_now_v = voltage_now_uv / 1_000_000.0 if voltage_now_uv is not None else None
        voltage_min_v = voltage_min_uv / 1_000_000.0 if voltage_min_uv is not None else None
        ref_v = voltage_now_v or voltage_min_v

        energy_now_uwh = _read_float(b / "energy_now")
        energy_full_uwh = _read_float(b / "energy_full")
        energy_design_uwh = _read_float(b / "energy_full_design")

        charge_now_uah = _read_float(b / "charge_now")
        charge_full_uah = _read_float(b / "charge_full")
        charge_design_uah = _read_float(b / "charge_full_design")

        energy_now_wh = energy_now_uwh / 1_000_000.0 if energy_now_uwh is not None else None
        energy_full_wh = energy_full_uwh / 1_000_000.0 if energy_full_uwh is not None else None
        energy_design_wh = energy_design_uwh / 1_000_000.0 if energy_design_uwh is not None else None

        charge_now_ah = charge_now_uah / 1_000_000.0 if charge_now_uah is not None else None
        charge_full_ah = charge_full_uah / 1_000_000.0 if charge_full_uah is not None else None
        charge_design_ah = charge_design_uah / 1_000_000.0 if charge_design_uah is not None else None

        # Derive Wh from Ah * V when kernel exposes charge_* instead of energy_*
        if energy_now_wh is None and charge_now_ah is not None and ref_v:
            energy_now_wh = charge_now_ah * ref_v
        if energy_full_wh is None and charge_full_ah is not None and ref_v:
            energy_full_wh = charge_full_ah * ref_v
        if energy_design_wh is None and charge_design_ah is not None and ref_v:
            energy_design_wh = charge_design_ah * ref_v

        power_uw = _read_float(b / "power_now")
        current_ua = _read_float(b / "current_now")
        power_w = abs(power_uw) / 1_000_000.0 if power_uw is not None else None
        current_a = abs(current_ua) / 1_000_000.0 if current_ua is not None else None
        if power_w is None and current_a is not None and voltage_now_v:
            power_w = current_a * voltage_now_v
        if current_a is None and power_w is not None and voltage_now_v and voltage_now_v > 0:
            current_a = power_w / voltage_now_v

        percentage = _read_float(b / "capacity")
        if percentage is None and energy_now_wh is not None and energy_full_wh and energy_full_wh > 0:
            percentage = (energy_now_wh / energy_full_wh) * 100.0
        if percentage is not None:
            percentage = max(0.0, min(100.0, percentage))

        health_pct: Optional[float] = None
        wear_pct: Optional[float] = None
        if energy_full_wh is not None and energy_design_wh and energy_design_wh > 0:
            health_pct = max(0.0, min(100.0, (energy_full_wh / energy_design_wh) * 100.0))
            wear_pct = max(0.0, 100.0 - health_pct)
        elif charge_full_ah is not None and charge_design_ah and charge_design_ah > 0:
            health_pct = max(0.0, min(100.0, (charge_full_ah / charge_design_ah) * 100.0))
            wear_pct = max(0.0, 100.0 - health_pct)

        temp_raw = _read_float(b / "temp")
        temperature_c = temp_raw / 10.0 if temp_raw is not None else None

        cycle_count = _read_int(b / "cycle_count")
        time_to_empty_min: Optional[float] = None
        time_to_full_min: Optional[float] = None
        if power_w and power_w > 0.2 and energy_now_wh is not None:
            if status == BatteryStatus.DISCHARGING:
                time_to_empty_min = (energy_now_wh / power_w) * 60.0
            elif status == BatteryStatus.CHARGING and energy_full_wh is not None:
                remaining = max(0.0, energy_full_wh - energy_now_wh)
                time_to_full_min = (remaining / power_w) * 60.0

        # Refresh profile lazily only if not cached yet; explicit refresh happens on demand
        if self._last_profile == PowerProfile.UNKNOWN:
            self._last_profile = self.get_power_profile()

        charge_start = _read_int(b / "charge_control_start_threshold")
        charge_end = _read_int(b / "charge_control_end_threshold")

        return BatteryInfo(
            present=present,
            device_name=b.name,
            percentage=percentage,
            status=status,
            ac_online=ac_online,
            energy_now_wh=energy_now_wh,
            energy_full_wh=energy_full_wh,
            energy_full_design_wh=energy_design_wh,
            power_now_w=power_w,
            voltage_now_v=voltage_now_v,
            voltage_min_design_v=voltage_min_v,
            current_now_a=current_a,
            charge_now_ah=charge_now_ah,
            charge_full_ah=charge_full_ah,
            charge_full_design_ah=charge_design_ah,
            temperature_c=temperature_c,
            cycle_count=cycle_count,
            health_percent=health_pct,
            wear_percent=wear_pct,
            time_to_empty_min=time_to_empty_min,
            time_to_full_min=time_to_full_min,
            capacity_level=_read_text(b / "capacity_level"),
            manufacturer=_read_text(b / "manufacturer") or "Unknown",
            model_name=_read_text(b / "model_name") or "Unknown",
            serial_number=_read_text(b / "serial_number") or "Unknown",
            technology=_read_text(b / "technology") or "Unknown",
            charge_control_start=charge_start,
            charge_control_end=charge_end,
            power_profile=self._last_profile,
            source=f"Linux sysfs ({b})",
            raw_fields=raw_fields,
        )

    def _detect_profile_backend(self) -> tuple[bool, tuple[PowerProfile, ...], str]:
        if shutil.which("powerprofilesctl"):
            rc, out, _ = _run_cmd(["powerprofilesctl", "list"], timeout=3.0)
            if rc == 0 and out:
                found: list[PowerProfile] = []
                for p in (PowerProfile.POWER_SAVER, PowerProfile.BALANCED, PowerProfile.PERFORMANCE):
                    if p.value in out:
                        found.append(p)
                if found:
                    return True, tuple(found), "powerprofilesctl"
        if shutil.which("tlp"):
            return True, (PowerProfile.POWER_SAVER, PowerProfile.BALANCED, PowerProfile.PERFORMANCE), "tlp"
        return False, (), "Unavailable (install power-profiles-daemon)"

    def _detect_hibernate_support(self) -> tuple[bool, str]:
        power_states = _read_text(self._power_state_path) or ""
        has_disk_state = "disk" in power_states.split()
        if not has_disk_state:
            return False, "Kernel does not advertise 'disk' sleep state (swap/hibernation disabled)."
        if shutil.which("systemctl"):
            rc, out, _ = _run_cmd(
                [
                    "gdbus",
                    "call",
                    "--system",
                    "--dest",
                    "org.freedesktop.login1",
                    "--object-path",
                    "/org/freedesktop/login1",
                    "--method",
                    "org.freedesktop.login1.Manager.CanHibernate",
                ],
                timeout=2.5,
            )
            if rc == 0 and ("'yes'" in out or "'challenge'" in out):
                return True, "Supported via systemd-logind."
            if rc == 0 and "'no'" in out:
                return False, "Disabled by systemd-logind (configure swap & resume= parameter)."
            return True, "Kernel reports disk sleep support; systemd hibernate available."
        return False, "systemctl not found."

    def get_capabilities(self, refresh: bool = False) -> SystemCapabilities:
        if self._capabilities_cache is not None and not refresh:
            return self._capabilities_cache

        if refresh:
            self._discover_supplies()
            self._last_profile = self.get_power_profile()

        can_profile, profiles, backend_name = self._detect_profile_backend()
        can_hibernate, hibernate_note = self._detect_hibernate_support()
        power_states = _read_text(self._power_state_path) or ""
        can_suspend = bool(shutil.which("systemctl")) and ("mem" in power_states or "freeze" in power_states)
        can_shutdown = bool(shutil.which("systemctl") or shutil.which("shutdown"))

        can_threshold = False
        threshold_note = "Not exposed by this laptop's battery firmware."
        if self._battery_dir is not None:
            end_file = self._battery_dir / "charge_control_end_threshold"
            if end_file.exists():
                can_threshold = True
                threshold_note = f"Supported via {end_file.name} (may require administrator rights)."

        self._capabilities_cache = SystemCapabilities(
            os_name="Linux",
            battery_present=self._battery_dir is not None,
            can_set_power_profile=can_profile,
            available_profiles=profiles,
            profile_backend=backend_name,
            can_suspend=can_suspend,
            can_hibernate=can_hibernate,
            hibernate_note=hibernate_note,
            can_shutdown=can_shutdown,
            can_set_charge_threshold=can_threshold,
            charge_threshold_note=threshold_note,
            can_notify=bool(shutil.which("notify-send")),
        )
        return self._capabilities_cache

    def get_power_profile(self) -> PowerProfile:
        if shutil.which("powerprofilesctl"):
            rc, out, _ = _run_cmd(["powerprofilesctl", "get"], timeout=2.5)
            if rc == 0:
                try:
                    profile = PowerProfile(out.strip())
                    self._last_profile = profile
                    return profile
                except ValueError:
                    pass
        return self._last_profile

    def set_power_profile(self, profile: PowerProfile) -> ActionResult:
        if profile == PowerProfile.UNKNOWN:
            return ActionResult(False, "Invalid power profile.")
        if shutil.which("powerprofilesctl"):
            rc, _, err = _run_cmd(["powerprofilesctl", "set", profile.value], timeout=5.0)
            if rc == 0:
                self._last_profile = profile
                return ActionResult(True, f"Power mode switched to {profile.label}.")
            return ActionResult(False, f"Failed to switch power mode: {err or 'permission denied'}")
        if shutil.which("tlp"):
            tlp_flag = "bat" if profile == PowerProfile.POWER_SAVER else "ac"
            rc, _, err = _run_cmd(["pkexec", "tlp", tlp_flag], timeout=10.0)
            if rc == 0:
                self._last_profile = profile
                return ActionResult(True, f"TLP mode switched to {tlp_flag.upper()} ({profile.label}).")
            return ActionResult(False, f"TLP switch failed: {err or 'cancelled or unauthorized'}")
        return ActionResult(False, "No supported power profile tool found (powerprofilesctl / tlp).")

    def set_charge_threshold(self, end_percent: int, start_percent: int | None = None) -> ActionResult:
        end_val = max(40, min(100, int(end_percent)))
        if self._battery_dir is None:
            return ActionResult(False, "No battery device found.")
        end_file = self._battery_dir / "charge_control_end_threshold"
        if not end_file.exists():
            return ActionResult(False, "Charge limit is not supported by this battery firmware.")

        try:
            end_file.write_text(f"{end_val}\n", encoding="utf-8")
            if start_percent is not None:
                start_file = self._battery_dir / "charge_control_start_threshold"
                if start_file.exists():
                    start_val = max(20, min(end_val - 5, int(start_percent)))
                    start_file.write_text(f"{start_val}\n", encoding="utf-8")
            return ActionResult(True, f"Charge limit set to {end_val}%.")
        except PermissionError:
            # Retry cleanly via pkexec if available
            if shutil.which("pkexec"):
                cmd = f"echo {end_val} > {end_file}"
                if start_percent is not None:
                    start_file = self._battery_dir / "charge_control_start_threshold"
                    if start_file.exists():
                        start_val = max(20, min(end_val - 5, int(start_percent)))
                        cmd = f"echo {start_val} > {start_file} && {cmd}"
                rc, _, err = _run_cmd(["pkexec", "sh", "-c", cmd], timeout=15.0)
                if rc == 0:
                    return ActionResult(True, f"Charge limit set to {end_val}%.")
                return ActionResult(False, f"Authorization failed: {err or 'cancelled'}")
            return ActionResult(False, "Administrator privileges required to update charge threshold.")
        except OSError as exc:
            return ActionResult(False, f"Failed to write charge threshold: {exc}")

    def suspend(self) -> ActionResult:
        if shutil.which("systemctl"):
            rc, _, err = _run_cmd(["systemctl", "suspend"], timeout=10.0)
            if rc == 0:
                return ActionResult(True, "System suspend requested.")
            return ActionResult(False, f"Suspend failed: {err}")
        return ActionResult(False, "systemctl is not available.")

    def hibernate(self) -> ActionResult:
        caps = self.get_capabilities()
        if not caps.can_hibernate:
            return ActionResult(False, f"Hibernation unavailable: {caps.hibernate_note}")
        if shutil.which("systemctl"):
            rc, _, err = _run_cmd(["systemctl", "hibernate"], timeout=10.0)
            if rc == 0:
                return ActionResult(True, "System hibernation requested.")
            return ActionResult(False, f"Hibernate failed: {err}")
        return ActionResult(False, "systemctl is not available.")

    def shutdown(self) -> ActionResult:
        if shutil.which("systemctl"):
            rc, _, err = _run_cmd(["systemctl", "poweroff"], timeout=10.0)
            if rc == 0:
                return ActionResult(True, "System shutdown initiated.")
            return ActionResult(False, f"Shutdown failed: {err}")
        if shutil.which("shutdown"):
            rc, _, err = _run_cmd(["shutdown", "-h", "now"], timeout=10.0)
            if rc == 0:
                return ActionResult(True, "System shutdown initiated.")
            return ActionResult(False, f"Shutdown failed: {err}")
        return ActionResult(False, "No shutdown command available.")
