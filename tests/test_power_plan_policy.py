"""Unit tests for remembering and restoring previous power modes for AC vs. battery."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from battermonitor.domain.models import AppSettings, BatteryInfo, BatteryStatus, PowerProfile
from battermonitor.services.power_plan_policy import PowerPlanPolicy


class PowerPlanPolicyTests(unittest.TestCase):
    def test_saves_per_source_and_restores_on_transition(self) -> None:
        policy = PowerPlanPolicy()
        settings = AppSettings()

        # First reading on AC while Performance -> saves plugged_in_profile
        ac_perf = BatteryInfo(present=True, ac_online=True, status=BatteryStatus.FULL, power_profile=PowerProfile.PERFORMANCE)
        d1 = policy.evaluate(ac_perf, settings)
        self.assertIsNone(d1.switch_to)
        self.assertTrue(d1.settings_changed)
        self.assertEqual(settings.plugged_in_profile, PowerProfile.PERFORMANCE)
        self.assertIsNone(settings.on_battery_profile)

        # Unplugs for first time -> keeps current mode (nothing saved for battery yet) and saves it
        bat_perf = BatteryInfo(present=True, ac_online=False, status=BatteryStatus.DISCHARGING, power_profile=PowerProfile.PERFORMANCE)
        d2 = policy.evaluate(bat_perf, settings)
        self.assertIsNone(d2.switch_to)
        self.assertEqual(settings.on_battery_profile, PowerProfile.PERFORMANCE)

        # User switches to Power Saver while on battery -> saves on_battery_profile
        self.assertTrue(policy.record_profile(False, PowerProfile.POWER_SAVER, settings))
        self.assertEqual(settings.on_battery_profile, PowerProfile.POWER_SAVER)
        self.assertEqual(settings.plugged_in_profile, PowerProfile.PERFORMANCE)

        # User plugs back in (power_profile still Power Saver on first poll) -> restores Performance
        ac_still_saver = BatteryInfo(present=True, ac_online=True, status=BatteryStatus.CHARGING, power_profile=PowerProfile.POWER_SAVER)
        d3 = policy.evaluate(ac_still_saver, settings)
        self.assertEqual(d3.switch_to, PowerProfile.PERFORMANCE)
        # Does NOT overwrite plugged_in_profile while restore is in flight
        self.assertEqual(settings.plugged_in_profile, PowerProfile.PERFORMANCE)

        # Still waiting for OS to finish switching -> does not clobber saved AC profile
        d4 = policy.evaluate(ac_still_saver, settings)
        self.assertIsNone(d4.switch_to)
        self.assertFalse(d4.settings_changed)
        self.assertEqual(settings.plugged_in_profile, PowerProfile.PERFORMANCE)

        # OS reports Performance -> restore finished
        d5 = policy.evaluate(ac_perf, settings)
        self.assertIsNone(d5.switch_to)

        # User unplugs again -> restores Power Saver
        d6 = policy.evaluate(bat_perf, settings)
        self.assertEqual(d6.switch_to, PowerProfile.POWER_SAVER)

    def test_steady_state_external_change_is_remembered(self) -> None:
        policy = PowerPlanPolicy()
        settings = AppSettings(on_battery_profile=PowerProfile.POWER_SAVER, plugged_in_profile=PowerProfile.PERFORMANCE)

        ac_perf = BatteryInfo(present=True, ac_online=True, power_profile=PowerProfile.PERFORMANCE)
        policy.evaluate(ac_perf, settings)

        # External tool (e.g. GNOME Quick Settings) changes mode to Balanced while on AC
        ac_bal = BatteryInfo(present=True, ac_online=True, power_profile=PowerProfile.BALANCED)
        d = policy.evaluate(ac_bal, settings)
        self.assertTrue(d.settings_changed)
        self.assertEqual(settings.plugged_in_profile, PowerProfile.BALANCED)

    def test_unknown_ac_is_ignored(self) -> None:
        policy = PowerPlanPolicy()
        settings = AppSettings()
        info = BatteryInfo(present=True, ac_online=None, power_profile=PowerProfile.PERFORMANCE)
        d = policy.evaluate(info, settings)
        self.assertIsNone(d.switch_to)
        self.assertFalse(d.settings_changed)

    def test_settings_roundtrip_persists_saved_profiles(self) -> None:
        original = AppSettings(
            on_battery_profile=PowerProfile.POWER_SAVER,
            plugged_in_profile=PowerProfile.PERFORMANCE,
        )
        restored = AppSettings.from_dict(original.to_dict())
        self.assertEqual(restored.on_battery_profile, PowerProfile.POWER_SAVER)
        self.assertEqual(restored.plugged_in_profile, PowerProfile.PERFORMANCE)

        # Invalid or missing values fall back cleanly to None
        empty = AppSettings.from_dict({"on_battery_profile": "invalid", "plugged_in_profile": None})
        self.assertIsNone(empty.on_battery_profile)
        self.assertIsNone(empty.plugged_in_profile)


if __name__ == "__main__":
    unittest.main()
