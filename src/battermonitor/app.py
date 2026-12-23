"""Application composition root (dependency injection) and CLI entry point."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import tkinter as tk
from typing import Sequence

from battermonitor import APP_NAME, __version__
from battermonitor.domain.events import EventBus
from battermonitor.infrastructure.factory import create_platform_backend
from battermonitor.infrastructure.notifier import SystemNotificationService
from battermonitor.infrastructure.repository import JsonSettingsRepository
from battermonitor.services.action_executor import ActionExecutor
from battermonitor.services.power_plan_policy import PowerPlanPolicy
from battermonitor.services.rule_engine import RuleEngine
from battermonitor.services.telemetry import TelemetryService
from battermonitor.ui.main_window import MainWindow


def _find_icon_path() -> Path | None:
    here = Path(__file__).resolve()
    candidates = (
        here.parents[2] / "assets" / "battermonitor.png",
        Path(sys.prefix) / "share" / "pixmaps" / "battermonitor.png",
        Path.home() / ".local" / "share" / "icons" / "battermonitor.png",
    )
    return next((c for c in candidates if c.exists()), None)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="battermonitor",
        description=f"{APP_NAME} — Cross-platform battery monitoring, diagnostics, and power automation.",
    )
    parser.add_argument("--version", action="store_true", help="Print version and exit.")
    parser.add_argument("--demo", action="store_true", help="Run with simulated battery telemetry.")
    parser.add_argument("--cli-report", action="store_true", help="Print battery & capability report as JSON and exit.")
    parser.add_argument("--dry-run", action="store_true", help="Start in safe dry-run mode (never suspend/hibernate/shutdown).")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.version:
        print(f"{APP_NAME} {__version__}")
        return 0

    reader, controller = create_platform_backend(demo=args.demo)

    if args.cli_report:
        info = reader.read_battery()
        caps = reader.get_capabilities(refresh=True)
        payload = {
            "app": APP_NAME,
            "version": __version__,
            "battery": {
                "device_name": info.device_name,
                "present": info.present,
                "percentage": info.percentage,
                "status": info.status.value,
                "ac_online": info.ac_online,
                "health_percent": info.health_percent,
                "wear_percent": info.wear_percent,
                "energy_now_wh": info.energy_now_wh,
                "energy_full_wh": info.energy_full_wh,
                "energy_full_design_wh": info.energy_full_design_wh,
                "power_now_w": info.power_now_w,
                "voltage_now_v": info.voltage_now_v,
                "cycle_count": info.cycle_count,
                "manufacturer": info.manufacturer,
                "model_name": info.model_name,
                "power_profile": info.power_profile.value,
                "source": info.source,
            },
            "capabilities": {
                "os_name": caps.os_name,
                "profile_backend": caps.profile_backend,
                "available_profiles": [p.value for p in caps.available_profiles],
                "can_suspend": caps.can_suspend,
                "can_hibernate": caps.can_hibernate,
                "hibernate_note": caps.hibernate_note,
                "can_shutdown": caps.can_shutdown,
                "can_set_charge_threshold": caps.can_set_charge_threshold,
            },
        }
        print(json.dumps(payload, indent=2))
        return 0

    repository = JsonSettingsRepository()
    settings = repository.load()
    if args.dry_run:
        settings.dry_run_mode = True

    event_bus = EventBus()
    notifier = SystemNotificationService()
    rule_engine = RuleEngine(
        hysteresis_percent=settings.hysteresis_percent,
        cooldown_seconds=settings.cooldown_seconds,
    )
    executor = ActionExecutor(controller=controller, notifier=notifier)
    telemetry = TelemetryService(
        reader=reader,
        event_bus=event_bus,
        interval_provider=lambda: settings.poll_interval_sec,
        adaptive_provider=lambda: settings.adaptive_polling,
    )

    root = tk.Tk()
    MainWindow(
        root=root,
        reader=reader,
        controller=controller,
        repository=repository,
        telemetry=telemetry,
        rule_engine=rule_engine,
        executor=executor,
        event_bus=event_bus,
        settings=settings,
        config_path=repository.path,
        icon_path=_find_icon_path(),
        power_plan_policy=PowerPlanPolicy(),
    )
    root.mainloop()
    return 0
