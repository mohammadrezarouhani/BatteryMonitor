"""Main application window: sidebar navigation, toast banner, view router, safe thread marshaling."""

from __future__ import annotations

from collections import deque
from datetime import datetime
import json
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread
import tkinter as tk
from tkinter import filedialog
from typing import Callable, Optional

from battermonitor import APP_NAME, __version__
from battermonitor.domain.events import EventBus
from battermonitor.domain.interfaces import BatteryReader, PowerController, SettingsRepository
from battermonitor.domain.models import (
    ActionResult,
    ActivityEntry,
    AppSettings,
    BatteryInfo,
    BatteryRule,
    PowerProfile,
    SystemCapabilities,
)
from battermonitor.services.action_executor import ActionExecutor
from battermonitor.services.power_plan_policy import PowerPlanPolicy
from battermonitor.services.rule_engine import RuleEngine
from battermonitor.services.telemetry import EVENT_TELEMETRY_UPDATED, TelemetryService
from battermonitor.ui.countdown_dialog import CountdownDialog
from battermonitor.ui.theme import apply_ttk_theme, get_palette, pick_fonts, status_color
from battermonitor.ui.views.details_view import DetailsView
from battermonitor.ui.views.overview_view import OverviewView
from battermonitor.ui.views.rules_view import RulesView
from battermonitor.ui.views.settings_view import SettingsView
from battermonitor.ui.widgets import ModernButton, PillBadge

NAV_ITEMS = (
    ("overview", "◉   Overview", "Live status & quick controls"),
    ("details", "▤   Battery Details", "Hardware, health & diagnostics"),
    ("rules", "⚡   Rules & Modes", "Power limits & automation"),
    ("settings", "⚙   Settings", "Performance, safety & logs"),
)


class MainWindow:
    """Top-level UI controller coordinating views, telemetry queue, and safe action execution."""

    def __init__(
        self,
        root: tk.Tk,
        reader: BatteryReader,
        controller: PowerController,
        repository: SettingsRepository,
        telemetry: TelemetryService,
        rule_engine: RuleEngine,
        executor: ActionExecutor,
        event_bus: EventBus,
        settings: AppSettings,
        config_path: Path,
        icon_path: Optional[Path] = None,
        power_plan_policy: Optional[PowerPlanPolicy] = None,
    ) -> None:
        self._root = root
        self._reader = reader
        self._controller = controller
        self._repository = repository
        self._telemetry = telemetry
        self._rule_engine = rule_engine
        self._executor = executor
        self._bus = event_bus
        self._settings = settings
        self._config_path = config_path
        self._power_plan_policy = power_plan_policy or PowerPlanPolicy()

        self._palette = get_palette(settings.theme)
        self._fonts = pick_fonts(root)
        self._queue: SimpleQueue[tuple[str, object]] = SimpleQueue()
        self._activity: deque[ActivityEntry] = deque(maxlen=120)
        self._active_tab = "overview"
        self._active_dialog: Optional[CountdownDialog] = None
        self._toast_after: Optional[str] = None
        self._poll_after: Optional[str] = None
        self._last_info: Optional[BatteryInfo] = None
        self._caps: Optional[SystemCapabilities] = None

        self._configure_root(icon_path)
        apply_ttk_theme(self._root, self._palette, self._fonts)
        self._build_layout()
        self._bind_shortcuts()
        self._unsubscribe_telemetry: Callable[[], None] = self._bus.subscribe(
            EVENT_TELEMETRY_UPDATED,
            lambda info: self._queue.put(("telemetry", info)),
        )

        self._log("info", f"{APP_NAME} v{__version__} started.")
        self._refresh_capabilities_async(refresh=False)
        self._telemetry.start()
        self._drain_queue()

    def _configure_root(self, icon_path: Optional[Path]) -> None:
        self._root.title(f"{APP_NAME} — Battery Optimization & Diagnostics")
        self._root.geometry("1080x720")
        self._root.minsize(880, 600)
        self._root.protocol("WM_DELETE_WINDOW", self.close)
        if icon_path and icon_path.exists():
            try:
                img = tk.PhotoImage(file=str(icon_path))
                self._root.iconphoto(True, img)
                self._icon_ref = img  # prevent GC
            except tk.TclError:
                pass

    def _build_layout(self) -> None:
        for w in self._root.winfo_children():
            w.destroy()

        p = self._palette
        ui = self._fonts["ui"]

        self._shell = tk.Frame(self._root, bg=p.bg)
        self._shell.pack(fill="both", expand=True)

        # Left sidebar
        self._sidebar = tk.Frame(
            self._shell,
            bg=p.sidebar,
            width=226,
            highlightbackground=p.border,
            highlightthickness=1,
        )
        self._sidebar.pack(side="left", fill="y")
        self._sidebar.pack_propagate(False)

        brand = tk.Frame(self._sidebar, bg=p.sidebar, padx=18, pady=20)
        brand.pack(fill="x")
        tk.Label(brand, text="BatterMonitor", bg=p.sidebar, fg=p.text, font=(ui, 15, "bold")).pack(anchor="w")
        tk.Label(brand, text=f"Power Suite  •  v{__version__}", bg=p.sidebar, fg=p.text_subtle, font=(ui, 8)).pack(anchor="w", pady=(2, 0))

        nav_wrap = tk.Frame(self._sidebar, bg=p.sidebar, padx=10)
        nav_wrap.pack(fill="x", pady=(6, 0))
        self._nav_buttons: dict[str, tk.Button] = {}
        for key, text, _subtitle in NAV_ITEMS:
            btn = tk.Button(
                nav_wrap,
                text=text,
                anchor="w",
                command=lambda k=key: self._select_tab(k),
                bg=p.accent_soft if key == self._active_tab else p.sidebar,
                fg=p.accent if key == self._active_tab else p.text_muted,
                activebackground=p.surface_hover,
                activeforeground=p.text,
                relief="flat",
                bd=0,
                cursor="hand2",
                font=(ui, 10, "bold" if key == self._active_tab else "normal"),
                padx=14,
                pady=10,
            )
            btn.pack(fill="x", pady=2)
            self._nav_buttons[key] = btn

        # Sidebar live footer
        footer = tk.Frame(
            self._sidebar, bg=p.surface_alt, padx=14, pady=12,
            highlightbackground=p.border, highlightthickness=1,
        )
        footer.pack(side="bottom", fill="x", padx=12, pady=14)
        self._mini_pct = tk.Label(footer, text="—", bg=p.surface_alt, fg=p.text, font=(ui, 14, "bold"))
        self._mini_pct.pack(anchor="w")
        self._mini_state = tk.Label(footer, text="Initializing…", bg=p.surface_alt, fg=p.text_muted, font=(ui, 8))
        self._mini_state.pack(anchor="w", pady=(2, 0))

        # Main right pane
        main_pane = tk.Frame(self._shell, bg=p.bg)
        main_pane.pack(side="left", fill="both", expand=True)

        # Header bar
        header = tk.Frame(main_pane, bg=p.bg, padx=24, pady=16)
        header.pack(fill="x")
        h_left = tk.Frame(header, bg=p.bg)
        h_left.pack(side="left")
        self._page_title = tk.Label(h_left, text="Overview", bg=p.bg, fg=p.text, font=(ui, 18, "bold"))
        self._page_title.pack(anchor="w")
        self._page_subtitle = tk.Label(h_left, text="Live status & quick controls", bg=p.bg, fg=p.text_muted, font=(ui, 9))
        self._page_subtitle.pack(anchor="w")

        h_right = tk.Frame(header, bg=p.bg)
        h_right.pack(side="right")
        self._dry_badge = PillBadge(h_right, "DRY RUN", p.warning, p.warning_soft, ui, size=8)
        if self._settings.dry_run_mode:
            self._dry_badge.pack(side="left", padx=(0, 8))
        ModernButton(
            h_right,
            text="◐" if p.name == "dark" else "◑",
            command=self._toggle_theme,
            palette=p,
            font_family=ui,
            variant="secondary",
            padx=10,
            pady=6,
        ).pack(side="left", padx=(0, 8))
        ModernButton(
            h_right,
            text="↻ Refresh",
            command=self._manual_refresh,
            palette=p,
            font_family=ui,
            variant="secondary",
            padx=12,
            pady=6,
        ).pack(side="left")

        # Toast bar (hidden by default)
        self._toast = tk.Label(
            main_pane,
            text="",
            bg=p.accent_soft,
            fg=p.text,
            font=(ui, 9, "bold"),
            padx=16,
            pady=8,
            anchor="w",
        )

        # Content container
        self._content = tk.Frame(main_pane, bg=p.bg, padx=24, pady=4)
        self._content.pack(fill="both", expand=True, pady=(0, 14))

        self._overview_view = OverviewView(
            self._content,
            p,
            self._fonts,
            on_set_profile=self._set_power_profile,
            on_open_rules=lambda: self._select_tab("rules"),
        )
        self._details_view = DetailsView(
            self._content,
            p,
            self._fonts,
            on_copy_report=self._copy_report,
        )
        self._rules_view = RulesView(
            self._content,
            p,
            self._fonts,
            on_set_profile=self._set_power_profile,
            on_set_charge_limit=self._set_charge_limit,
            on_settings_changed=self._on_settings_changed,
            on_test_rule=self._test_rule,
        )
        self._settings_view = SettingsView(
            self._content,
            p,
            self._fonts,
            config_path_str=str(self._config_path),
            on_settings_changed=self._on_settings_changed,
            on_theme_change=self._apply_theme_name,
            on_export_report=self._export_report,
        )

        self._views: dict[str, tk.Frame] = {
            "overview": self._overview_view,
            "details": self._details_view,
            "rules": self._rules_view,
            "settings": self._settings_view,
        }
        self._select_tab(self._active_tab)

        if self._last_info is not None:
            self._push_info_to_views(self._last_info)
        self._settings_view.update_settings(self._settings)
        self._settings_view.update_log(self._activity)

    def _bind_shortcuts(self) -> None:
        self._root.bind("<Control-Key-1>", lambda _e: self._select_tab("overview"))
        self._root.bind("<Control-Key-2>", lambda _e: self._select_tab("details"))
        self._root.bind("<Control-Key-3>", lambda _e: self._select_tab("rules"))
        self._root.bind("<Control-Key-4>", lambda _e: self._select_tab("settings"))
        self._root.bind("<Control-r>", lambda _e: self._manual_refresh())
        self._root.bind("<Control-t>", lambda _e: self._toggle_theme())

    def _select_tab(self, key: str) -> None:
        self._active_tab = key
        p = self._palette
        ui = self._fonts["ui"]
        for k, view in self._views.items():
            if k == key:
                view.pack(fill="both", expand=True)
            else:
                view.pack_forget()
        for k, btn in self._nav_buttons.items():
            active = k == key
            btn.configure(
                bg=p.accent_soft if active else p.sidebar,
                fg=p.accent if active else p.text_muted,
                font=(ui, 10, "bold" if active else "normal"),
            )
        for k, text, subtitle in NAV_ITEMS:
            if k == key:
                self._page_title.configure(text=text.split("   ", 1)[-1])
                self._page_subtitle.configure(text=subtitle)
                break

    def _toggle_theme(self) -> None:
        next_theme = "light" if self._settings.theme == "dark" else "dark"
        self._apply_theme_name(next_theme)

    def _apply_theme_name(self, theme_name: str) -> None:
        if theme_name not in {"dark", "light"}:
            return
        self._settings.theme = theme_name
        self._save_settings()
        self._palette = get_palette(theme_name)
        apply_ttk_theme(self._root, self._palette, self._fonts)
        self._build_layout()
        self._show_toast(f"Switched to {theme_name.title()} theme.", "info")

    def _manual_refresh(self) -> None:
        self._refresh_capabilities_async(refresh=True)
        self._telemetry.request_refresh()
        self._show_toast("Refreshing battery telemetry…", "info")

    def _refresh_capabilities_async(self, refresh: bool) -> None:
        def worker() -> None:
            caps = self._reader.get_capabilities(refresh=refresh)
            self._queue.put(("caps", caps))

        Thread(target=worker, name="BatterMonitorCaps", daemon=True).start()

    def _set_power_profile(self, profile: PowerProfile, *, remember: bool = True) -> None:
        if remember and self._last_info is not None:
            if self._power_plan_policy.record_profile(self._last_info.ac_online, profile, self._settings):
                self._save_settings()

        def worker() -> None:
            res = self._controller.set_power_profile(profile)
            self._queue.put(("action_result", res))
            if res.success:
                self._telemetry.request_refresh()

        Thread(target=worker, name="BatterMonitorProfile", daemon=True).start()

    def _set_charge_limit(self, end_percent: int) -> None:
        def worker() -> None:
            res = self._controller.set_charge_threshold(end_percent)
            self._queue.put(("action_result", res))
            if res.success:
                self._telemetry.request_refresh()

        Thread(target=worker, name="BatterMonitorLimit", daemon=True).start()

    def _on_settings_changed(self, settings: AppSettings) -> None:
        self._settings = settings
        self._rule_engine.configure(settings.hysteresis_percent, settings.cooldown_seconds)
        self._save_settings()
        if settings.dry_run_mode:
            self._dry_badge.pack(side="left", padx=(0, 8))
        else:
            self._dry_badge.pack_forget()
        self._settings_view.update_settings(settings)
        if self._last_info is not None:
            self._overview_view.update_data(self._last_info, self._telemetry.get_history(), self._caps, self._settings)
            self._rules_view.update_data(self._last_info, self._caps, self._settings)

    def _save_settings(self) -> None:
        try:
            self._repository.save(self._settings)
        except OSError as exc:
            self._log("error", f"Failed to save settings: {exc}")
            self._show_toast(f"Could not save settings: {exc}", "error")

    def _test_rule(self, rule: BatteryRule) -> None:
        info = self._last_info or BatteryInfo(present=True, percentage=float(rule.threshold))
        res = self._executor.execute(rule, info, dry_run=True)
        self._log("action", res.message)
        self._show_toast(res.message, "info")

    def _execute_rule(self, rule: BatteryRule, info: BatteryInfo) -> None:
        if self._settings.dry_run_mode:
            res = self._executor.execute(rule, info, dry_run=True)
            self._log("action", res.message)
            self._show_toast(res.message, "warning")
            return

        if rule.action.is_destructive and rule.require_confirmation:
            if self._active_dialog is not None:
                return
            self._log("warning", f"Countdown started for rule '{rule.name}' ({self._settings.countdown_seconds}s).")

            def _do_run() -> None:
                self._active_dialog = None
                self._run_rule_async(rule, info)

            def _do_cancel() -> None:
                self._active_dialog = None
                msg = f"Cancelled scheduled {rule.action.label.lower()} ({rule.name})."
                self._log("info", msg)
                self._show_toast(msg, "info")

            self._active_dialog = CountdownDialog(
                self._root,
                self._palette,
                self._fonts["ui"],
                rule,
                self._settings.countdown_seconds,
                on_confirm=_do_run,
                on_cancel=_do_cancel,
            )
            return

        self._run_rule_async(rule, info)

    def _run_rule_async(self, rule: BatteryRule, info: BatteryInfo) -> None:
        def worker() -> None:
            res = self._executor.execute(rule, info, dry_run=False)
            self._queue.put(("action_result", res))

        Thread(target=worker, name="BatterMonitorAction", daemon=True).start()

    def _build_report_dict(self) -> dict[str, object]:
        info = self._last_info
        caps = self._caps
        return {
            "app": APP_NAME,
            "version": __version__,
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "battery": None
            if info is None
            else {
                "device_name": info.device_name,
                "present": info.present,
                "percentage": info.percentage,
                "status": info.status.value,
                "ac_online": info.ac_online,
                "energy_now_wh": info.energy_now_wh,
                "energy_full_wh": info.energy_full_wh,
                "energy_full_design_wh": info.energy_full_design_wh,
                "health_percent": info.health_percent,
                "wear_percent": info.wear_percent,
                "power_now_w": info.power_now_w,
                "voltage_now_v": info.voltage_now_v,
                "current_now_a": info.current_now_a,
                "cycle_count": info.cycle_count,
                "temperature_c": info.temperature_c,
                "manufacturer": info.manufacturer,
                "model_name": info.model_name,
                "serial_number": info.serial_number,
                "technology": info.technology,
                "power_profile": info.power_profile.value,
                "source": info.source,
                "raw_fields": info.raw_fields,
            },
            "capabilities": None
            if caps is None
            else {
                "os_name": caps.os_name,
                "profile_backend": caps.profile_backend,
                "can_suspend": caps.can_suspend,
                "can_hibernate": caps.can_hibernate,
                "hibernate_note": caps.hibernate_note,
                "can_shutdown": caps.can_shutdown,
                "can_set_charge_threshold": caps.can_set_charge_threshold,
                "charge_threshold_note": caps.charge_threshold_note,
            },
        }

    def _copy_report(self) -> None:
        text = json.dumps(self._build_report_dict(), indent=2)
        self._root.clipboard_clear()
        self._root.clipboard_append(text)
        self._show_toast("Diagnostic report copied to clipboard.", "success")

    def _export_report(self) -> None:
        path_str = filedialog.asksaveasfilename(
            parent=self._root,
            title="Export Battery Report",
            defaultextension=".json",
            initialfile="battermonitor-report.json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
        )
        if not path_str:
            return
        try:
            Path(path_str).write_text(json.dumps(self._build_report_dict(), indent=2), encoding="utf-8")
            self._log("info", f"Exported report to {path_str}.")
            self._show_toast(f"Report saved to {Path(path_str).name}.", "success")
        except OSError as exc:
            self._show_toast(f"Export failed: {exc}", "error")

    def _log(self, level: str, message: str) -> None:
        entry = ActivityEntry(
            timestamp=datetime.now().strftime("%H:%M:%S"),
            level=level,
            message=message,
        )
        self._activity.append(entry)
        if hasattr(self, "_settings_view"):
            self._settings_view.update_log(self._activity)

    def _show_toast(self, message: str, kind: str = "info") -> None:
        p = self._palette
        colors = {
            "success": (p.success, p.success_soft),
            "warning": (p.warning, p.warning_soft),
            "error": (p.danger, p.danger_soft),
            "info": (p.info, p.info_soft),
        }
        fg, bg = colors.get(kind, (p.text, p.accent_soft))
        self._toast.configure(text=message, fg=fg, bg=bg)
        self._toast.pack(fill="x", padx=24, pady=(0, 8), before=self._content)
        if self._toast_after is not None:
            self._root.after_cancel(self._toast_after)
        self._toast_after = self._root.after(4200, self._hide_toast)

    def _hide_toast(self) -> None:
        self._toast_after = None
        self._toast.pack_forget()

    def _push_info_to_views(self, info: BatteryInfo) -> None:
        p = self._palette
        history = self._telemetry.get_history()
        self._overview_view.update_data(info, history, self._caps, self._settings)
        self._details_view.update_data(info, self._caps)
        self._rules_view.update_data(info, self._caps, self._settings)

        charging = info.status.value in {"Charging", "Full"}
        if info.present and info.percentage is not None:
            self._mini_pct.configure(text=f"{info.percentage:.0f}%", fg=status_color(p, info.percentage, charging))
            self._mini_state.configure(text=f"{info.status.value}  •  {info.power_profile.label}")
        else:
            self._mini_pct.configure(text="AC Only", fg=p.info)
            self._mini_state.configure(text="No battery detected")

    def _apply_auto_power_plan(self, info: BatteryInfo) -> None:
        decision = self._power_plan_policy.evaluate(info, self._settings)
        if decision.settings_changed:
            self._save_settings()
        target = decision.switch_to
        if target is None:
            return
        source = "Plugged In (AC)" if info.ac_online else "On Battery"
        if self._settings.dry_run_mode:
            msg = f"[Dry Run] Restoring previous {source} mode: {target.label}."
            self._log("action", msg)
            self._show_toast(msg, "warning")
            return
        self._log("action", f"Restoring previous {source} mode: {target.label}.")
        self._set_power_profile(target, remember=False)

    def _drain_queue(self) -> None:
        try:
            while True:
                kind, payload = self._queue.get_nowait()
                if kind == "caps":
                    self._caps = payload  # type: ignore[assignment]
                    if self._last_info is not None:
                        self._push_info_to_views(self._last_info)
                elif kind == "telemetry":
                    info: BatteryInfo = payload  # type: ignore[assignment]
                    self._last_info = info
                    self._push_info_to_views(info)
                    self._apply_auto_power_plan(info)
                    if self._settings.auto_evaluate_rules:
                        matched = self._rule_engine.evaluate(info, self._settings.rules)
                        if matched:
                            # Execute highest priority rule first
                            self._execute_rule(matched[0], info)
                elif kind == "action_result":
                    res: ActionResult = payload  # type: ignore[assignment]
                    self._log("action" if res.success else "error", res.message)
                    self._show_toast(res.message, "success" if res.success else "error")
        except Empty:
            pass
        if self._poll_after is not None:
            self._root.after_cancel(self._poll_after)
        self._poll_after = self._root.after(150, self._drain_queue)

    def close(self) -> None:
        if self._poll_after is not None:
            self._root.after_cancel(self._poll_after)
            self._poll_after = None
        if self._toast_after is not None:
            self._root.after_cancel(self._toast_after)
            self._toast_after = None
        self._unsubscribe_telemetry()
        self._telemetry.stop(timeout=1.5)
        self._root.destroy()
