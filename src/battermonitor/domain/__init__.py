"""Domain layer package."""

from battermonitor.domain.models import (
    ActionResult,
    ActivityEntry,
    AppSettings,
    BatteryInfo,
    BatteryRule,
    BatteryStatus,
    PowerProfile,
    RuleAction,
    RuleTriggerMode,
    SystemCapabilities,
    TelemetrySample,
    default_rules,
)

__all__ = [
    "ActionResult",
    "ActivityEntry",
    "AppSettings",
    "BatteryInfo",
    "BatteryRule",
    "BatteryStatus",
    "PowerProfile",
    "RuleAction",
    "RuleTriggerMode",
    "SystemCapabilities",
    "TelemetrySample",
    "default_rules",
]
