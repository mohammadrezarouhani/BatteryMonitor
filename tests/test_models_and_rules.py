"""Tests for domain models, RuleEngine hysteresis/cooldown/priority, and ActionExecutor."""

from __future__ import annotations

import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from battermonitor.domain.models import (
    ActionResult,
    AppSettings,
    BatteryInfo,
    BatteryRule,
    BatteryStatus,
    PowerProfile,
    RuleAction,
    RuleTriggerMode,
)
from battermonitor.services.action_executor import ActionExecutor
from battermonitor.services.rule_engine import RuleEngine


class _FakeController:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def get_power_profile(self) -> PowerProfile:
        return PowerProfile.BALANCED

    def set_power_profile(self, profile: PowerProfile) -> ActionResult:
        self.calls.append(f"profile:{profile.value}")
        return ActionResult(True, f"set {profile.value}")

    def set_charge_threshold(self, end_percent: int, start_percent: int | None = None) -> ActionResult:
        self.calls.append(f"limit:{end_percent}")
        return ActionResult(True, "ok")

    def suspend(self) -> ActionResult:
        self.calls.append("suspend")
        return ActionResult(True, "suspended")

    def hibernate(self) -> ActionResult:
        self.calls.append("hibernate")
        return ActionResult(True, "hibernated")

    def shutdown(self) -> ActionResult:
        self.calls.append("shutdown")
        return ActionResult(True, "shutdown")


class _FakeNotifier:
    def __init__(self) -> None:
        self.messages: list[str] = []

    def notify(self, title: str, message: str, urgency: str = "normal") -> ActionResult:
        self.messages.append(f"{title}: {message}")
        return ActionResult(True, "sent")


class RuleEngineTests(unittest.TestCase):
    def test_discharging_rule_triggers_and_latches_with_hysteresis(self) -> None:
        engine = RuleEngine(hysteresis_percent=3, cooldown_seconds=10)
        rule = BatteryRule(
            id="r1",
            name="Shutdown at 20%",
            trigger_mode=RuleTriggerMode.DISCHARGING_BELOW,
            threshold=20,
            action=RuleAction.SHUTDOWN,
            enabled=True,
        )

        # Above threshold -> does not trigger
        above = BatteryInfo(present=True, percentage=25.0, status=BatteryStatus.DISCHARGING, ac_online=False)
        self.assertEqual(engine.evaluate(above, [rule], now=100.0), [])

        # Hits 20% -> triggers once
        at_20 = BatteryInfo(present=True, percentage=20.0, status=BatteryStatus.DISCHARGING, ac_online=False)
        self.assertEqual(len(engine.evaluate(at_20, [rule], now=110.0)), 1)

        # Still at 20% (even after cooldown) -> stays latched
        self.assertEqual(engine.evaluate(at_20, [rule], now=200.0), [])

        # Recovers only to 22% (< 20 + 3) -> still latched
        at_22 = BatteryInfo(present=True, percentage=22.0, status=BatteryStatus.DISCHARGING, ac_online=False)
        self.assertEqual(engine.evaluate(at_22, [rule], now=210.0), [])

        # Recovers to 23% (>= 20 + 3) -> unlatched
        at_23 = BatteryInfo(present=True, percentage=23.0, status=BatteryStatus.DISCHARGING, ac_online=False)
        self.assertEqual(engine.evaluate(at_23, [rule], now=220.0), [])

        # Drops to 19% again -> triggers again
        at_19 = BatteryInfo(present=True, percentage=19.0, status=BatteryStatus.DISCHARGING, ac_online=False)
        self.assertEqual(len(engine.evaluate(at_19, [rule], now=230.0)), 1)

    def test_priority_orders_shutdown_above_hibernate_and_notify(self) -> None:
        engine = RuleEngine(hysteresis_percent=3, cooldown_seconds=10)
        rules = [
            BatteryRule(id="n", name="Warn", threshold=25, action=RuleAction.NOTIFY),
            BatteryRule(id="h", name="Hib", threshold=20, action=RuleAction.HIBERNATE),
            BatteryRule(id="s", name="Off", threshold=20, action=RuleAction.SHUTDOWN),
        ]
        info = BatteryInfo(present=True, percentage=18.0, status=BatteryStatus.DISCHARGING, ac_online=False)
        matched = engine.evaluate(info, rules, now=50.0)
        self.assertEqual([r.action for r in matched], [RuleAction.SHUTDOWN, RuleAction.HIBERNATE, RuleAction.NOTIFY])

    def test_on_battery_edge_detection(self) -> None:
        engine = RuleEngine(cooldown_seconds=10)
        rule = BatteryRule(id="eco", name="Eco", trigger_mode=RuleTriggerMode.ON_BATTERY, action=RuleAction.SET_PROFILE)
        ac = BatteryInfo(present=True, percentage=80.0, status=BatteryStatus.CHARGING, ac_online=True)
        bat = BatteryInfo(present=True, percentage=79.0, status=BatteryStatus.DISCHARGING, ac_online=False)
        self.assertEqual(engine.evaluate(ac, [rule], now=1.0), [])
        self.assertEqual(len(engine.evaluate(bat, [rule], now=20.0)), 1)
        self.assertEqual(engine.evaluate(bat, [rule], now=40.0), [])

    def test_dry_run_executor_never_calls_destructive_methods(self) -> None:
        ctrl = _FakeController()
        notifier = _FakeNotifier()
        executor = ActionExecutor(ctrl, notifier)
        info = BatteryInfo(present=True, percentage=15.0, status=BatteryStatus.DISCHARGING)
        for act in (RuleAction.SHUTDOWN, RuleAction.HIBERNATE, RuleAction.SUSPEND, RuleAction.SET_PROFILE):
            rule = BatteryRule(name=act.label, action=act)
            res = executor.execute(rule, info, dry_run=True)
            self.assertTrue(res.success)
            self.assertTrue(res.dry_run)
        self.assertEqual(ctrl.calls, [])
        self.assertEqual(notifier.messages, [])

    def test_settings_roundtrip_and_clamping(self) -> None:
        raw = {
            "theme": "invalid",
            "poll_interval_sec": 0.1,
            "countdown_seconds": 999,
            "rules": [{"name": "Test", "threshold": 200, "action": "shutdown", "trigger_mode": "discharging_below"}],
        }
        settings = AppSettings.from_dict(raw)
        self.assertEqual(settings.theme, "dark")
        self.assertEqual(settings.poll_interval_sec, 1.0)
        self.assertEqual(settings.countdown_seconds, 300)
        self.assertEqual(settings.rules[0].threshold, 100)


if __name__ == "__main__":
    unittest.main()
