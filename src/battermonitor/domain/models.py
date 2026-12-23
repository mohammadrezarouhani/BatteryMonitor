"""Domain models for battery telemetry, system capabilities, rules, and settings."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional
import uuid


class BatteryStatus(str, Enum):
    CHARGING = "Charging"
    DISCHARGING = "Discharging"
    FULL = "Full"
    NOT_CHARGING = "Not charging"
    UNKNOWN = "Unknown"


class PowerProfile(str, Enum):
    POWER_SAVER = "power-saver"
    BALANCED = "balanced"
    PERFORMANCE = "performance"
    UNKNOWN = "unknown"

    @property
    def label(self) -> str:
        labels = {
            PowerProfile.POWER_SAVER: "Power Saver",
            PowerProfile.BALANCED: "Balanced",
            PowerProfile.PERFORMANCE: "Performance",
            PowerProfile.UNKNOWN: "Unknown",
        }
        return labels[self]

    @property
    def description(self) -> str:
        descriptions = {
            PowerProfile.POWER_SAVER: "Maximize runtime with lower power limits",
            PowerProfile.BALANCED: "Everyday mix of responsiveness and efficiency",
            PowerProfile.PERFORMANCE: "Peak speed and higher thermal envelope",
            PowerProfile.UNKNOWN: "Current profile could not be determined",
        }
        return descriptions[self]


class RuleAction(str, Enum):
    NOTIFY = "notify"
    SET_PROFILE = "set_profile"
    SUSPEND = "suspend"
    HIBERNATE = "hibernate"
    SHUTDOWN = "shutdown"

    @property
    def label(self) -> str:
        labels = {
            RuleAction.NOTIFY: "Send Notification",
            RuleAction.SET_PROFILE: "Switch Power Mode",
            RuleAction.SUSPEND: "Suspend / Sleep",
            RuleAction.HIBERNATE: "Hibernate",
            RuleAction.SHUTDOWN: "Shut Down",
        }
        return labels[self]

    @property
    def is_destructive(self) -> bool:
        return self in {RuleAction.SHUTDOWN, RuleAction.HIBERNATE, RuleAction.SUSPEND}

    @property
    def priority(self) -> int:
        """Higher value takes precedence when multiple rules match simultaneously."""
        priorities = {
            RuleAction.SHUTDOWN: 100,
            RuleAction.HIBERNATE: 80,
            RuleAction.SUSPEND: 60,
            RuleAction.SET_PROFILE: 40,
            RuleAction.NOTIFY: 20,
        }
        return priorities[self]


class RuleTriggerMode(str, Enum):
    DISCHARGING_BELOW = "discharging_below"
    CHARGING_ABOVE = "charging_above"
    ON_BATTERY = "on_battery"
    ON_AC = "on_ac"

    @property
    def label(self) -> str:
        labels = {
            RuleTriggerMode.DISCHARGING_BELOW: "Discharging ≤ threshold",
            RuleTriggerMode.CHARGING_ABOVE: "Charging ≥ threshold",
            RuleTriggerMode.ON_BATTERY: "Switched to battery",
            RuleTriggerMode.ON_AC: "Plugged into AC",
        }
        return labels[self]


@dataclass(frozen=True)
class BatteryInfo:
    """Normalized snapshot of battery hardware and electrical state."""

    present: bool = False
    device_name: str = "BAT0"
    percentage: Optional[float] = None
    status: BatteryStatus = BatteryStatus.UNKNOWN
    ac_online: Optional[bool] = None
    energy_now_wh: Optional[float] = None
    energy_full_wh: Optional[float] = None
    energy_full_design_wh: Optional[float] = None
    power_now_w: Optional[float] = None
    voltage_now_v: Optional[float] = None
    voltage_min_design_v: Optional[float] = None
    current_now_a: Optional[float] = None
    charge_now_ah: Optional[float] = None
    charge_full_ah: Optional[float] = None
    charge_full_design_ah: Optional[float] = None
    temperature_c: Optional[float] = None
    cycle_count: Optional[int] = None
    health_percent: Optional[float] = None
    wear_percent: Optional[float] = None
    time_to_empty_min: Optional[float] = None
    time_to_full_min: Optional[float] = None
    capacity_level: Optional[str] = None
    manufacturer: str = "Unknown"
    model_name: str = "Unknown"
    serial_number: str = "Unknown"
    technology: str = "Unknown"
    charge_control_start: Optional[int] = None
    charge_control_end: Optional[int] = None
    power_profile: PowerProfile = PowerProfile.UNKNOWN
    source: str = "Unknown"
    raw_fields: dict[str, str] = field(default_factory=dict)
    timestamp: float = field(default_factory=lambda: datetime.now(timezone.utc).timestamp())


@dataclass(frozen=True)
class SystemCapabilities:
    """Runtime OS and hardware capability flags detected once per session."""

    os_name: str = "Unknown"
    battery_present: bool = False
    can_set_power_profile: bool = False
    available_profiles: tuple[PowerProfile, ...] = ()
    profile_backend: str = "Unavailable"
    can_suspend: bool = False
    can_hibernate: bool = False
    hibernate_note: str = ""
    can_shutdown: bool = False
    can_set_charge_threshold: bool = False
    charge_threshold_note: str = ""
    can_notify: bool = False


@dataclass(frozen=True)
class TelemetrySample:
    """Compact historical data point stored in a bounded ring buffer."""

    timestamp: float
    percentage: Optional[float]
    power_w: Optional[float]
    voltage_v: Optional[float]
    status: BatteryStatus


@dataclass
class BatteryRule:
    """User-configurable automation rule evaluated against live battery state."""

    name: str
    trigger_mode: RuleTriggerMode = RuleTriggerMode.DISCHARGING_BELOW
    threshold: int = 20
    action: RuleAction = RuleAction.NOTIFY
    target_profile: PowerProfile = PowerProfile.POWER_SAVER
    enabled: bool = True
    require_confirmation: bool = True
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])

    def describe(self) -> str:
        if self.trigger_mode == RuleTriggerMode.DISCHARGING_BELOW:
            cond = f"When discharging ≤ {self.threshold}%"
        elif self.trigger_mode == RuleTriggerMode.CHARGING_ABOVE:
            cond = f"When charging ≥ {self.threshold}%"
        elif self.trigger_mode == RuleTriggerMode.ON_BATTERY:
            cond = "When unplugged from AC"
        else:
            cond = "When plugged into AC"

        if self.action == RuleAction.SET_PROFILE:
            act = f"switch to {self.target_profile.label}"
        else:
            act = self.action.label.lower()
        return f"{cond} → {act}"

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "trigger_mode": self.trigger_mode.value,
            "threshold": int(self.threshold),
            "action": self.action.value,
            "target_profile": self.target_profile.value,
            "enabled": bool(self.enabled),
            "require_confirmation": bool(self.require_confirmation),
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "BatteryRule":
        try:
            trigger = RuleTriggerMode(str(data.get("trigger_mode", RuleTriggerMode.DISCHARGING_BELOW.value)))
        except ValueError:
            trigger = RuleTriggerMode.DISCHARGING_BELOW
        try:
            action = RuleAction(str(data.get("action", RuleAction.NOTIFY.value)))
        except ValueError:
            action = RuleAction.NOTIFY
        try:
            profile = PowerProfile(str(data.get("target_profile", PowerProfile.POWER_SAVER.value)))
        except ValueError:
            profile = PowerProfile.POWER_SAVER

        raw_threshold = data.get("threshold", 20)
        try:
            threshold = max(1, min(100, int(raw_threshold)))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            threshold = 20

        return cls(
            id=str(data.get("id") or uuid.uuid4().hex[:10]),
            name=str(data.get("name") or "Battery Rule"),
            trigger_mode=trigger,
            threshold=threshold,
            action=action,
            target_profile=profile,
            enabled=bool(data.get("enabled", True)),
            require_confirmation=bool(data.get("require_confirmation", action.is_destructive)),
        )


@dataclass(frozen=True)
class ActionResult:
    """Outcome returned by a power controller or rule action command."""

    success: bool
    message: str
    dry_run: bool = False


@dataclass(frozen=True)
class ActivityEntry:
    """Timestamped log entry displayed in Settings and persisted in memory."""

    timestamp: str
    level: str  # "info" | "warning" | "action" | "error"
    message: str


def default_rules() -> list[BatteryRule]:
    """Safe, practical out-of-the-box rules (destructive actions opt-in)."""
    return [
        BatteryRule(
            id="default-low-warn",
            name="Low Battery Warning",
            trigger_mode=RuleTriggerMode.DISCHARGING_BELOW,
            threshold=25,
            action=RuleAction.NOTIFY,
            enabled=True,
            require_confirmation=False,
        ),
        BatteryRule(
            id="default-eco-switch",
            name="Auto Power Saver",
            trigger_mode=RuleTriggerMode.DISCHARGING_BELOW,
            threshold=30,
            action=RuleAction.SET_PROFILE,
            target_profile=PowerProfile.POWER_SAVER,
            enabled=False,
            require_confirmation=False,
        ),
        BatteryRule(
            id="default-hibernate",
            name="Hibernate on Critical Battery",
            trigger_mode=RuleTriggerMode.DISCHARGING_BELOW,
            threshold=20,
            action=RuleAction.HIBERNATE,
            enabled=False,
            require_confirmation=True,
        ),
        BatteryRule(
            id="default-shutdown",
            name="Shut Down on Low Battery",
            trigger_mode=RuleTriggerMode.DISCHARGING_BELOW,
            threshold=15,
            action=RuleAction.SHUTDOWN,
            enabled=False,
            require_confirmation=True,
        ),
    ]


@dataclass
class AppSettings:
    """Persisted user preferences and automation rules."""

    theme: str = "dark"  # "dark" | "light"
    adaptive_polling: bool = True
    poll_interval_sec: float = 3.0
    countdown_seconds: int = 30
    hysteresis_percent: int = 3
    cooldown_seconds: int = 180
    dry_run_mode: bool = False
    auto_evaluate_rules: bool = True
    on_battery_profile: Optional[PowerProfile] = None
    plugged_in_profile: Optional[PowerProfile] = None
    rules: list[BatteryRule] = field(default_factory=default_rules)

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": 1,
            "theme": self.theme if self.theme in {"dark", "light"} else "dark",
            "adaptive_polling": bool(self.adaptive_polling),
            "poll_interval_sec": max(1.0, min(60.0, float(self.poll_interval_sec))),
            "countdown_seconds": max(5, min(300, int(self.countdown_seconds))),
            "hysteresis_percent": max(1, min(15, int(self.hysteresis_percent))),
            "cooldown_seconds": max(10, min(3600, int(self.cooldown_seconds))),
            "dry_run_mode": bool(self.dry_run_mode),
            "auto_evaluate_rules": bool(self.auto_evaluate_rules),
            "on_battery_profile": self.on_battery_profile.value if self.on_battery_profile else None,
            "plugged_in_profile": self.plugged_in_profile.value if self.plugged_in_profile else None,
            "rules": [r.to_dict() for r in self.rules],
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "AppSettings":
        theme = str(data.get("theme", "dark"))
        if theme not in {"dark", "light"}:
            theme = "dark"

        def _num(key: str, default: float, lo: float, hi: float) -> float:
            try:
                return max(lo, min(hi, float(data.get(key, default))))  # type: ignore[arg-type]
            except (TypeError, ValueError):
                return default

        raw_rules = data.get("rules")
        if isinstance(raw_rules, list) and len(raw_rules) > 0:
            rules = [BatteryRule.from_dict(r) for r in raw_rules if isinstance(r, dict)]
        elif isinstance(raw_rules, list):
            rules = []
        else:
            rules = default_rules()

        def _opt_profile(key: str) -> Optional[PowerProfile]:
            raw = data.get(key)
            if raw in (None, "", "unknown"):
                return None
            try:
                val = PowerProfile(str(raw))
                return val if val != PowerProfile.UNKNOWN else None
            except ValueError:
                return None

        return cls(
            theme=theme,
            adaptive_polling=bool(data.get("adaptive_polling", True)),
            poll_interval_sec=_num("poll_interval_sec", 3.0, 1.0, 60.0),
            countdown_seconds=int(_num("countdown_seconds", 30, 5, 300)),
            hysteresis_percent=int(_num("hysteresis_percent", 3, 1, 15)),
            cooldown_seconds=int(_num("cooldown_seconds", 180, 10, 3600)),
            dry_run_mode=bool(data.get("dry_run_mode", False)),
            auto_evaluate_rules=bool(data.get("auto_evaluate_rules", True)),
            on_battery_profile=_opt_profile("on_battery_profile"),
            plugged_in_profile=_opt_profile("plugged_in_profile"),
            rules=rules,
        )
