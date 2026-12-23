"""Remembers and restores the previous power mode separately for AC and battery."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from battermonitor.domain.models import AppSettings, BatteryInfo, PowerProfile


@dataclass(frozen=True)
class PowerPlanDecision:
    """Outcome of processing a telemetry tick for AC/battery power-mode memory."""

    switch_to: Optional[PowerProfile] = None
    settings_changed: bool = False


class PowerPlanPolicy:
    """Saves the active power mode per power source and restores it on AC/battery switch.

    - While staying on AC, any mode change updates ``settings.plugged_in_profile``.
    - While staying on battery, any mode change updates ``settings.on_battery_profile``.
    - When ``ac_online`` transitions, returns the previously saved mode for the new source
      without overwriting it with the old source's mode.
    """

    def __init__(self) -> None:
        self._last_ac_online: Optional[bool] = None
        self._pending_restore_for_ac: Optional[bool] = None
        self._pending_restore_target: Optional[PowerProfile] = None

    def reset(self) -> None:
        self._last_ac_online = None
        self._pending_restore_for_ac = None
        self._pending_restore_target = None

    def record_profile(self, ac_online: Optional[bool], profile: PowerProfile, settings: AppSettings) -> bool:
        """Persist a manual or active power mode for the given power source."""
        if ac_online is None or profile == PowerProfile.UNKNOWN:
            return False
        # Manual override supersedes any pending transition restore
        if self._pending_restore_for_ac == ac_online:
            self._pending_restore_for_ac = None
            self._pending_restore_target = None
        if ac_online:
            if settings.plugged_in_profile != profile:
                settings.plugged_in_profile = profile
                return True
        else:
            if settings.on_battery_profile != profile:
                settings.on_battery_profile = profile
                return True
        return False

    def evaluate(self, info: BatteryInfo, settings: AppSettings) -> PowerPlanDecision:
        """Update remembered profile during steady state or restore on AC transition."""
        if info.ac_online is None:
            return PowerPlanDecision()

        # First reading: record current power source & remember current mode if none saved yet
        if self._last_ac_online is None:
            self._last_ac_online = info.ac_online
            changed = self.record_profile(info.ac_online, info.power_profile, settings)
            return PowerPlanDecision(settings_changed=changed)

        # Transition between AC and battery: restore saved mode for the new source
        if info.ac_online != self._last_ac_online:
            self._last_ac_online = info.ac_online
            saved = settings.plugged_in_profile if info.ac_online else settings.on_battery_profile
            if saved is not None and saved != PowerProfile.UNKNOWN and saved != info.power_profile:
                self._pending_restore_for_ac = info.ac_online
                self._pending_restore_target = saved
                return PowerPlanDecision(switch_to=saved)
            self._pending_restore_for_ac = None
            self._pending_restore_target = None
            changed = self.record_profile(info.ac_online, info.power_profile, settings)
            return PowerPlanDecision(settings_changed=changed)

        # Steady state: wait until an in-flight restore completes before capturing mode
        if self._pending_restore_for_ac == info.ac_online:
            if info.power_profile == self._pending_restore_target:
                self._pending_restore_for_ac = None
                self._pending_restore_target = None
            return PowerPlanDecision()

        changed = self.record_profile(info.ac_online, info.power_profile, settings)
        return PowerPlanDecision(settings_changed=changed)
