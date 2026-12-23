"""Thread-safe lightweight Observer / EventBus for decoupled communication."""

from __future__ import annotations

from collections import defaultdict
from threading import RLock
from typing import Any, Callable

Subscriber = Callable[[Any], None]


class EventBus:
    """Publish-subscribe bus used between telemetry, rule engine, and UI layers."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._subscribers: dict[str, list[Subscriber]] = defaultdict(list)

    def subscribe(self, event_name: str, callback: Subscriber) -> Callable[[], None]:
        with self._lock:
            self._subscribers[event_name].append(callback)

        def unsubscribe() -> None:
            with self._lock:
                listeners = self._subscribers.get(event_name)
                if listeners and callback in listeners:
                    listeners.remove(callback)

        return unsubscribe

    def publish(self, event_name: str, payload: Any = None) -> None:
        with self._lock:
            listeners = list(self._subscribers.get(event_name, ()))
        for listener in listeners:
            listener(payload)
