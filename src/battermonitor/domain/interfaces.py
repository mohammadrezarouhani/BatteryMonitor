"""Segregated protocols defining backend, repository, and command contracts (ISP/DIP)."""

from __future__ import annotations

from typing import Protocol

from battermonitor.domain.models import (
    ActionResult,
    AppSettings,
    BatteryInfo,
    BatteryRule,
    PowerProfile,
    SystemCapabilities,
)


class BatteryReader(Protocol):
    """Reads live battery telemetry and static system capabilities."""

    def read_battery(self) -> BatteryInfo: ...

    def get_capabilities(self, refresh: bool = False) -> SystemCapabilities: ...


class PowerController(Protocol):
    """Executes OS-level power profile, charge limit, and lifecycle commands."""

    def get_power_profile(self) -> PowerProfile: ...

    def set_power_profile(self, profile: PowerProfile) -> ActionResult: ...

    def set_charge_threshold(self, end_percent: int, start_percent: int | None = None) -> ActionResult: ...

    def suspend(self) -> ActionResult: ...

    def hibernate(self) -> ActionResult: ...

    def shutdown(self) -> ActionResult: ...


class NotificationService(Protocol):
    """Delivers desktop notifications to the user."""

    def notify(self, title: str, message: str, urgency: str = "normal") -> ActionResult: ...


class SettingsRepository(Protocol):
    """Loads and atomically saves application settings and rules."""

    def load(self) -> AppSettings: ...

    def save(self, settings: AppSettings) -> None: ...


class RuleActionHandler(Protocol):
    """Command interface for executing a triggered battery rule."""

    def execute(self, rule: BatteryRule, info: BatteryInfo, dry_run: bool) -> ActionResult: ...
