"""Tests for atomic JSON persistence and TelemetryService ring buffer/adaptive polling."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from battermonitor.domain.events import EventBus
from battermonitor.domain.models import AppSettings, BatteryInfo, BatteryStatus
from battermonitor.infrastructure.demo_backend import DemoBatteryBackend
from battermonitor.infrastructure.repository import JsonSettingsRepository
from battermonitor.services.telemetry import EVENT_TELEMETRY_UPDATED, TelemetryService


class RepositoryAndTelemetryTests(unittest.TestCase):
    def test_atomic_save_load_and_corrupt_recovery(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "settings.json"
            repo = JsonSettingsRepository(cfg)
            settings = AppSettings(theme="light", countdown_seconds=45, dry_run_mode=True)
            repo.save(settings)

            loaded = repo.load()
            self.assertEqual(loaded.theme, "light")
            self.assertEqual(loaded.countdown_seconds, 45)
            self.assertTrue(loaded.dry_run_mode)

            # Corrupt file falls back cleanly to defaults
            cfg.write_text("{broken json", encoding="utf-8")
            recovered = repo.load()
            self.assertEqual(recovered.theme, "dark")
            self.assertGreater(len(recovered.rules), 0)

    def test_ring_buffer_bound_and_adaptive_interval(self) -> None:
        bus = EventBus()
        seen: list[BatteryInfo] = []
        bus.subscribe(EVENT_TELEMETRY_UPDATED, seen.append)
        backend = DemoBatteryBackend(initial_percent=50.0)
        svc = TelemetryService(backend, bus, interval_provider=lambda: 3.0, adaptive_provider=lambda: True, history_size=12)

        for _ in range(20):
            svc.poll_once()

        self.assertEqual(len(seen), 20)
        self.assertEqual(len(svc.get_history()), 12)

        full_info = BatteryInfo(present=True, percentage=100.0, status=BatteryStatus.FULL)
        low_info = BatteryInfo(present=True, percentage=15.0, status=BatteryStatus.DISCHARGING)
        self.assertGreaterEqual(svc.compute_next_interval(full_info), 8.0)
        self.assertLessEqual(svc.compute_next_interval(low_info), 1.5)


if __name__ == "__main__":
    unittest.main()
