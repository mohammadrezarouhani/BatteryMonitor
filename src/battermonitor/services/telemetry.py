"""Adaptive background telemetry service with bounded ring buffer."""

from __future__ import annotations

from collections import deque
from threading import Event, RLock, Thread
from typing import Callable, Optional

from battermonitor.domain.events import EventBus
from battermonitor.domain.interfaces import BatteryReader
from battermonitor.domain.models import BatteryInfo, BatteryStatus, TelemetrySample

EVENT_TELEMETRY_UPDATED = "telemetry.updated"


class TelemetryService:
    """Polls the injected BatteryReader on a daemon thread without blocking the UI."""

    def __init__(
        self,
        reader: BatteryReader,
        event_bus: EventBus,
        interval_provider: Callable[[], float] | None = None,
        adaptive_provider: Callable[[], bool] | None = None,
        history_size: int = 240,
    ) -> None:
        self._reader = reader
        self._bus = event_bus
        self._interval_provider = interval_provider or (lambda: 3.0)
        self._adaptive_provider = adaptive_provider or (lambda: True)
        self._history: deque[TelemetrySample] = deque(maxlen=max(10, history_size))
        self._latest: Optional[BatteryInfo] = None
        self._lock = RLock()
        self._stop_event = Event()
        self._wake_event = Event()
        self._thread: Optional[Thread] = None

    @property
    def latest(self) -> Optional[BatteryInfo]:
        with self._lock:
            return self._latest

    def get_history(self) -> list[TelemetrySample]:
        with self._lock:
            return list(self._history)

    def poll_once(self) -> BatteryInfo:
        info = self._reader.read_battery()
        sample = TelemetrySample(
            timestamp=info.timestamp,
            percentage=info.percentage,
            power_w=info.power_now_w,
            voltage_v=info.voltage_now_v,
            status=info.status,
        )
        with self._lock:
            self._latest = info
            self._history.append(sample)
        self._bus.publish(EVENT_TELEMETRY_UPDATED, info)
        return info

    def compute_next_interval(self, info: Optional[BatteryInfo]) -> float:
        base = max(1.0, min(60.0, float(self._interval_provider())))
        if not self._adaptive_provider() or info is None or not info.present:
            return base
        if info.status == BatteryStatus.FULL:
            return max(base, 8.0)
        if info.status == BatteryStatus.DISCHARGING and info.percentage is not None:
            if info.percentage <= 25.0:
                return min(base, 1.5)
        return base

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._wake_event.clear()
        self._thread = Thread(target=self._run_loop, name="BatterMonitorTelemetry", daemon=True)
        self._thread.start()

    def request_refresh(self) -> None:
        """Wake the polling loop immediately for an instant manual refresh."""
        self._wake_event.set()

    def stop(self, timeout: float = 2.0) -> None:
        self._stop_event.set()
        self._wake_event.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
            self._thread = None

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            info: Optional[BatteryInfo] = None
            try:
                info = self.poll_once()
            except Exception:
                info = None
            wait_sec = self.compute_next_interval(info)
            self._wake_event.wait(timeout=wait_sec)
            self._wake_event.clear()
