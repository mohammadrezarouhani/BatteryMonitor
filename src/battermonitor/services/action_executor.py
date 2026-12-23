"""Command-pattern registry executing BatteryRule actions cleanly (OCP)."""

from __future__ import annotations

from battermonitor.domain.interfaces import NotificationService, PowerController, RuleActionHandler
from battermonitor.domain.models import ActionResult, BatteryInfo, BatteryRule, RuleAction


class NotifyCommand:
    def __init__(self, notifier: NotificationService) -> None:
        self._notifier = notifier

    def execute(self, rule: BatteryRule, info: BatteryInfo, dry_run: bool) -> ActionResult:
        pct = f"{info.percentage:.0f}%" if info.percentage is not None else "unknown"
        msg = f"{rule.name}: battery is at {pct} ({info.status.value})."
        if dry_run:
            return ActionResult(True, f"[Dry Run] Would send notification: {msg}", dry_run=True)
        urgency = "critical" if (info.percentage is not None and info.percentage <= 20) else "normal"
        return self._notifier.notify("BatterMonitor Alert", msg, urgency=urgency)


class SetProfileCommand:
    def __init__(self, controller: PowerController) -> None:
        self._controller = controller

    def execute(self, rule: BatteryRule, info: BatteryInfo, dry_run: bool) -> ActionResult:
        if dry_run:
            return ActionResult(
                True,
                f"[Dry Run] Would switch power mode to {rule.target_profile.label}.",
                dry_run=True,
            )
        return self._controller.set_power_profile(rule.target_profile)


class SuspendCommand:
    def __init__(self, controller: PowerController) -> None:
        self._controller = controller

    def execute(self, rule: BatteryRule, info: BatteryInfo, dry_run: bool) -> ActionResult:
        if dry_run:
            return ActionResult(True, f"[Dry Run] Would suspend system ({rule.name}).", dry_run=True)
        return self._controller.suspend()


class HibernateCommand:
    def __init__(self, controller: PowerController) -> None:
        self._controller = controller

    def execute(self, rule: BatteryRule, info: BatteryInfo, dry_run: bool) -> ActionResult:
        if dry_run:
            return ActionResult(True, f"[Dry Run] Would hibernate system ({rule.name}).", dry_run=True)
        return self._controller.hibernate()


class ShutdownCommand:
    def __init__(self, controller: PowerController) -> None:
        self._controller = controller

    def execute(self, rule: BatteryRule, info: BatteryInfo, dry_run: bool) -> ActionResult:
        if dry_run:
            return ActionResult(True, f"[Dry Run] Would shut down system ({rule.name}).", dry_run=True)
        return self._controller.shutdown()


class ActionExecutor:
    """Dispatches rules to registered RuleActionHandler commands."""

    def __init__(self, controller: PowerController, notifier: NotificationService) -> None:
        self._handlers: dict[RuleAction, RuleActionHandler] = {
            RuleAction.NOTIFY: NotifyCommand(notifier),
            RuleAction.SET_PROFILE: SetProfileCommand(controller),
            RuleAction.SUSPEND: SuspendCommand(controller),
            RuleAction.HIBERNATE: HibernateCommand(controller),
            RuleAction.SHUTDOWN: ShutdownCommand(controller),
        }

    def register(self, action: RuleAction, handler: RuleActionHandler) -> None:
        """Open for extension without modifying existing dispatch logic."""
        self._handlers[action] = handler

    def execute(self, rule: BatteryRule, info: BatteryInfo, dry_run: bool = False) -> ActionResult:
        handler = self._handlers.get(rule.action)
        if handler is None:
            return ActionResult(False, f"No handler registered for action: {rule.action.value}")
        return handler.execute(rule, info, dry_run=dry_run)
