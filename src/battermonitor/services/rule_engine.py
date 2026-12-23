"""Rule evaluation engine with hysteresis, cooldown, and action priority."""

from __future__ import annotations

import time
from typing import Iterable, Optional

from battermonitor.domain.models import BatteryInfo, BatteryRule, BatteryStatus, RuleTriggerMode


class RuleEngine:
    """Evaluates battery automation rules safely without thrashing or duplicate triggers."""

    def __init__(self, hysteresis_percent: int = 3, cooldown_seconds: int = 180) -> None:
        self._hysteresis = max(1, min(15, int(hysteresis_percent)))
        self._cooldown = max(10, min(3600, int(cooldown_seconds)))
        self._fired_at: dict[str, float] = {}
        self._latched: set[str] = set()
        self._last_ac_online: Optional[bool] = None

    def configure(self, hysteresis_percent: int, cooldown_seconds: int) -> None:
        self._hysteresis = max(1, min(15, int(hysteresis_percent)))
        self._cooldown = max(10, min(3600, int(cooldown_seconds)))

    def reset_state(self) -> None:
        self._fired_at.clear()
        self._latched.clear()
        self._last_ac_online = None

    def evaluate(
        self,
        info: BatteryInfo,
        rules: Iterable[BatteryRule],
        now: Optional[float] = None,
    ) -> list[BatteryRule]:
        """Return matching rules sorted highest-priority first.

        Hysteresis keeps threshold rules latched until battery recovers past
        ``threshold + hysteresis`` (or drops below ``threshold - hysteresis``
        for charging rules), preventing repeated triggers around a boundary.
        """
        if not info.present:
            return []

        ts = time.monotonic() if now is None else float(now)
        ac_changed_to_battery = self._last_ac_online is True and info.ac_online is False
        ac_changed_to_ac = self._last_ac_online is False and info.ac_online is True
        if info.ac_online is not None:
            self._last_ac_online = info.ac_online

        triggered: list[BatteryRule] = []
        active_ids: set[str] = set()

        for rule in rules:
            if not rule.enabled:
                self._latched.discard(rule.id)
                continue
            active_ids.add(rule.id)

            matched = False
            mode = rule.trigger_mode

            if mode == RuleTriggerMode.DISCHARGING_BELOW:
                if info.percentage is not None:
                    is_discharging = info.status == BatteryStatus.DISCHARGING or info.ac_online is False
                    if is_discharging and info.percentage <= rule.threshold:
                        if rule.id not in self._latched:
                            matched = True
                    elif (not is_discharging) or info.percentage >= (rule.threshold + self._hysteresis):
                        self._latched.discard(rule.id)

            elif mode == RuleTriggerMode.CHARGING_ABOVE:
                if info.percentage is not None:
                    is_charging = info.status in {BatteryStatus.CHARGING, BatteryStatus.FULL} or info.ac_online is True
                    if is_charging and info.percentage >= rule.threshold:
                        if rule.id not in self._latched:
                            matched = True
                    elif (not is_charging) or info.percentage <= (rule.threshold - self._hysteresis):
                        self._latched.discard(rule.id)

            elif mode == RuleTriggerMode.ON_BATTERY:
                if ac_changed_to_battery:
                    matched = True

            elif mode == RuleTriggerMode.ON_AC:
                if ac_changed_to_ac:
                    matched = True

            if not matched:
                continue

            last_fired = self._fired_at.get(rule.id)
            if last_fired is not None and (ts - last_fired) < self._cooldown:
                continue

            self._fired_at[rule.id] = ts
            if mode in {RuleTriggerMode.DISCHARGING_BELOW, RuleTriggerMode.CHARGING_ABOVE}:
                self._latched.add(rule.id)
            triggered.append(rule)

        # Garbage-collect deleted rules
        self._latched.intersection_update(active_ids)
        self._fired_at = {k: v for k, v in self._fired_at.items() if k in active_ids}

        triggered.sort(key=lambda r: r.action.priority, reverse=True)
        return triggered
