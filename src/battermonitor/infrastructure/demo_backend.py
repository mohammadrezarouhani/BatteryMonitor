"""Simulated battery backend for testing and hardware-free demo mode."""

from __future__ import annotations

import math
import time

from battermonitor.domain.models import (
    ActionResult,
    BatteryInfo,
    BatteryStatus,
    PowerProfile,
    SystemCapabilities,
)


class DemoBatteryBackend:
    """Provides realistic, slowly changing telemetry without touching real hardware."""

    def __init__(self, initial_percent: float = 72.0) -> None:
        self._percent = float(initial_percent)
        self._status = BatteryStatus.DISCHARGING
        self._profile = PowerProfile.BALANCED
        self._charge_limit = 80
        self._start_time = time.monotonic()

    def read_battery(self) -> BatteryInfo:
        elapsed = time.monotonic() - self._start_time
        if self._status == BatteryStatus.DISCHARGING:
            self._percent = max(8.0, self._percent - 0.12)
            power_w = 11.4 + 2.1 * math.sin(elapsed / 6.0)
        elif self._status == BatteryStatus.CHARGING:
            self._percent = min(float(self._charge_limit), self._percent + 0.35)
            power_w = 34.0 + 3.0 * math.cos(elapsed / 5.0)
        else:
            power_w = 0.0

        design_wh = 58.0
        full_wh = 53.2
        now_wh = full_wh * (self._percent / 100.0)
        voltage_v = 11.2 + (self._percent / 100.0) * 1.6
        current_a = power_w / voltage_v if voltage_v > 0 else 0.0
        tte = (now_wh / power_w) * 60.0 if self._status == BatteryStatus.DISCHARGING and power_w > 0.2 else None
        ttf = ((full_wh - now_wh) / power_w) * 60.0 if self._status == BatteryStatus.CHARGING and power_w > 0.2 else None

        return BatteryInfo(
            present=True,
            device_name="BAT-DEMO",
            percentage=round(self._percent, 1),
            status=self._status,
            ac_online=self._status != BatteryStatus.DISCHARGING,
            energy_now_wh=round(now_wh, 2),
            energy_full_wh=full_wh,
            energy_full_design_wh=design_wh,
            power_now_w=round(power_w, 2),
            voltage_now_v=round(voltage_v, 3),
            voltage_min_design_v=11.4,
            current_now_a=round(current_a, 3),
            temperature_c=round(33.5 + 1.5 * math.sin(elapsed / 12.0), 1),
            cycle_count=142,
            health_percent=round((full_wh / design_wh) * 100.0, 1),
            wear_percent=round(100.0 - (full_wh / design_wh) * 100.0, 1),
            time_to_empty_min=tte,
            time_to_full_min=ttf,
            capacity_level="Normal",
            manufacturer="Demo Corp",
            model_name="BM-SIM-58Wh",
            serial_number="DEMO-0001",
            technology="Li-ion",
            charge_control_start=self._charge_limit - 10,
            charge_control_end=self._charge_limit,
            power_profile=self._profile,
            source="Simulated Demo Backend",
            raw_fields={
                "status": self._status.value,
                "capacity": f"{self._percent:.1f}",
                "energy_full_design": str(int(design_wh * 1_000_000)),
                "energy_full": str(int(full_wh * 1_000_000)),
            },
        )

    def get_capabilities(self, refresh: bool = False) -> SystemCapabilities:
        return SystemCapabilities(
            os_name="Demo",
            battery_present=True,
            can_set_power_profile=True,
            available_profiles=(PowerProfile.POWER_SAVER, PowerProfile.BALANCED, PowerProfile.PERFORMANCE),
            profile_backend="Simulated",
            can_suspend=True,
            can_hibernate=True,
            hibernate_note="Simulated (no real action executed).",
            can_shutdown=True,
            can_set_charge_threshold=True,
            charge_threshold_note="Simulated charge threshold control.",
            can_notify=True,
        )

    def get_power_profile(self) -> PowerProfile:
        return self._profile

    def set_power_profile(self, profile: PowerProfile) -> ActionResult:
        self._profile = profile
        return ActionResult(True, f"[Demo] Switched power mode to {profile.label}.", dry_run=True)

    def set_charge_threshold(self, end_percent: int, start_percent: int | None = None) -> ActionResult:
        self._charge_limit = max(40, min(100, int(end_percent)))
        return ActionResult(True, f"[Demo] Charge limit updated to {self._charge_limit}%.", dry_run=True)

    def suspend(self) -> ActionResult:
        return ActionResult(True, "[Demo] Would suspend the system.", dry_run=True)

    def hibernate(self) -> ActionResult:
        return ActionResult(True, "[Demo] Would hibernate the system.", dry_run=True)

    def shutdown(self) -> ActionResult:
        return ActionResult(True, "[Demo] Would shut down the system.", dry_run=True)
