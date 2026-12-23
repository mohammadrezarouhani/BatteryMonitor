"""Tests for Linux sysfs battery parsing across energy_* and charge_* hardware layouts."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from battermonitor.domain.models import BatteryStatus
from battermonitor.infrastructure.linux_backend import LinuxBatteryBackend


class LinuxBackendTests(unittest.TestCase):
    def test_parses_energy_based_sysfs_with_blank_power(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "power_supply"
            bat = root / "BAT1"
            ac = root / "ACAD"
            bat.mkdir(parents=True)
            ac.mkdir(parents=True)
            power_state = Path(tmp) / "power_state"
            power_state.write_text("freeze mem\n", encoding="utf-8")

            files = {
                "type": "Battery",
                "present": "1",
                "capacity": "88",
                "status": "Full",
                "energy_now": "42720000",
                "energy_full": "42720000",
                "energy_full_design": "47310000",
                "power_now": "",
                "voltage_now": "12935000",
                "voltage_min_design": "11400000",
                "cycle_count": "0",
                "manufacturer": "Hewlett-Packard ",
                "model_name": "PABAS0241231",
                "technology": "Li-ion",
            }
            for k, v in files.items():
                (bat / k).write_text(v, encoding="utf-8")
            (ac / "type").write_text("Mains", encoding="utf-8")
            (ac / "online").write_text("1", encoding="utf-8")

            backend = LinuxBatteryBackend(power_supply_root=root, power_state_path=power_state)
            info = backend.read_battery()
            caps = backend.get_capabilities(refresh=True)

            self.assertTrue(info.present)
            self.assertEqual(info.status, BatteryStatus.FULL)
            self.assertTrue(info.ac_online)
            self.assertEqual(info.manufacturer, "Hewlett-Packard")
            self.assertAlmostEqual(info.health_percent or 0, (42.72 / 47.31) * 100, places=2)
            self.assertIsNone(info.power_now_w)
            self.assertFalse(caps.can_hibernate)
            self.assertFalse(caps.can_set_charge_threshold)

    def test_parses_charge_based_sysfs_and_derives_wh_and_eta(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "power_supply"
            bat = root / "BAT0"
            ac = root / "AC"
            bat.mkdir(parents=True)
            ac.mkdir(parents=True)
            power_state = Path(tmp) / "power_state"
            power_state.write_text("freeze mem disk\n", encoding="utf-8")

            files = {
                "type": "Battery",
                "present": "1",
                "status": "Discharging",
                "charge_now": "2000000",
                "charge_full": "4000000",
                "charge_full_design": "5000000",
                "current_now": "1000000",
                "voltage_now": "12000000",
                "charge_control_end_threshold": "80",
            }
            for k, v in files.items():
                (bat / k).write_text(v, encoding="utf-8")
            (ac / "type").write_text("Mains", encoding="utf-8")
            (ac / "online").write_text("0", encoding="utf-8")

            backend = LinuxBatteryBackend(power_supply_root=root, power_state_path=power_state)
            info = backend.read_battery()
            caps = backend.get_capabilities(refresh=True)

            self.assertAlmostEqual(info.percentage or 0, 50.0, places=1)
            self.assertAlmostEqual(info.health_percent or 0, 80.0, places=1)
            self.assertAlmostEqual(info.energy_now_wh or 0, 24.0, places=2)
            self.assertAlmostEqual(info.power_now_w or 0, 12.0, places=2)
            self.assertAlmostEqual(info.time_to_empty_min or 0, 120.0, places=1)
            self.assertTrue(caps.can_set_charge_threshold)
            self.assertEqual(info.charge_control_end, 80)


if __name__ == "__main__":
    unittest.main()
