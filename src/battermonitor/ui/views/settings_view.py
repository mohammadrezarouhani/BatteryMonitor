"""Settings view: theme, polling performance, safety guardrails, export, activity log."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional, Sequence

from battermonitor.domain.models import ActivityEntry, AppSettings
from battermonitor.ui.theme import ThemePalette, bind_mousewheel
from battermonitor.ui.widgets import ModernButton, ModernCard, ToggleSwitch


class SettingsView(tk.Frame):
    """Application preferences, safety tuning, diagnostic export, and event log."""

    def __init__(
        self,
        parent: tk.Misc,
        palette: ThemePalette,
        fonts: dict[str, str],
        config_path_str: str,
        on_settings_changed: Callable[[AppSettings], None],
        on_theme_change: Callable[[str], None],
        on_export_report: Callable[[], None],
    ) -> None:
        super().__init__(parent, bg=palette.bg, bd=0)
        self._palette = palette
        self._fonts = fonts
        self._config_path_str = config_path_str
        self._on_settings_changed = on_settings_changed
        self._on_theme_change = on_theme_change
        self._on_export_report = on_export_report
        self._settings: Optional[AppSettings] = None
        self._log_entries: list[ActivityEntry] = []
        self._build()

    def _build(self) -> None:
        for w in self.winfo_children():
            w.destroy()

        p = self._palette
        ui = self._fonts["ui"]
        mono = self._fonts["mono"]
        self.configure(bg=p.bg)

        canvas = tk.Canvas(self, bg=p.bg, bd=0, highlightthickness=0)
        vsb = tk.Scrollbar(self, orient="vertical", command=canvas.yview, bg=p.surface_alt, troughcolor=p.bg, bd=0)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        inner = tk.Frame(canvas, bg=p.bg)
        win_id = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win_id, width=e.width))
        bind_mousewheel(canvas, inner)

        # Appearance
        app_card = ModernCard(inner, p, padding=(18, 15))
        app_card.pack(fill="x", pady=(0, 12))
        tk.Label(app_card.body, text="Appearance", bg=p.surface, fg=p.text, font=(ui, 11, "bold")).pack(anchor="w", pady=(0, 10))
        row_t = tk.Frame(app_card.body, bg=p.surface)
        row_t.pack(fill="x")
        tk.Label(row_t, text="Color Theme", bg=p.surface, fg=p.text_muted, font=(ui, 10)).pack(side="left")
        t_btns = tk.Frame(row_t, bg=p.surface)
        t_btns.pack(side="right")
        self._dark_btn = ModernButton(
            t_btns, "Dark", lambda: self._on_theme_change("dark"), p, ui,
            variant="primary" if p.name == "dark" else "secondary", padx=12, pady=5,
        )
        self._dark_btn.pack(side="left", padx=(0, 6))
        self._light_btn = ModernButton(
            t_btns, "Light", lambda: self._on_theme_change("light"), p, ui,
            variant="primary" if p.name == "light" else "secondary", padx=12, pady=5,
        )
        self._light_btn.pack(side="left")

        # Performance & Safety
        perf_card = ModernCard(inner, p, padding=(18, 15))
        perf_card.pack(fill="x", pady=(0, 12))
        tk.Label(perf_card.body, text="Performance & Rule Safety", bg=p.surface, fg=p.text, font=(ui, 11, "bold")).pack(anchor="w", pady=(0, 10))

        self._adaptive_sw = self._switch_row(
            perf_card.body,
            "Adaptive Polling",
            "Slow down when full on AC, speed up when battery drops below 25%.",
            True,
            lambda v: self._update(adaptive_polling=v),
        )
        self._dry_run_sw = self._switch_row(
            perf_card.body,
            "Dry-Run Mode (Safe Testing)",
            "Log triggered rules without executing suspend, hibernate, or shutdown.",
            False,
            lambda v: self._update(dry_run_mode=v),
        )

        self._poll_spin = self._spin_row(
            perf_card.body, "Base Polling Interval (seconds)", 1, 60, 3,
            lambda v: self._update(poll_interval_sec=float(v)),
        )
        self._count_spin = self._spin_row(
            perf_card.body, "Destructive Action Countdown (seconds)", 5, 300, 30,
            lambda v: self._update(countdown_seconds=int(v)),
        )
        self._hyst_spin = self._spin_row(
            perf_card.body, "Hysteresis Recovery Buffer (%)", 1, 15, 3,
            lambda v: self._update(hysteresis_percent=int(v)),
        )
        self._cool_spin = self._spin_row(
            perf_card.body, "Rule Cooldown (seconds)", 10, 3600, 180,
            lambda v: self._update(cooldown_seconds=int(v)),
        )

        # Storage & Export
        data_card = ModernCard(inner, p, padding=(18, 15))
        data_card.pack(fill="x", pady=(0, 12))
        dh = tk.Frame(data_card.body, bg=p.surface)
        dh.pack(fill="x")
        dl = tk.Frame(dh, bg=p.surface)
        dl.pack(side="left", fill="x", expand=True)
        tk.Label(dl, text="Configuration & Reports", bg=p.surface, fg=p.text, font=(ui, 11, "bold")).pack(anchor="w")
        tk.Label(dl, text=f"Saved at: {self._config_path_str}", bg=p.surface, fg=p.text_subtle, font=(ui, 8)).pack(anchor="w", pady=(3, 0))
        ModernButton(dh, "Export Report (JSON)", self._on_export_report, p, ui, variant="secondary").pack(side="right")

        # Activity Log
        log_card = ModernCard(inner, p, padding=(18, 15))
        log_card.pack(fill="x", pady=(0, 8))
        tk.Label(log_card.body, text="Recent Activity Log", bg=p.surface, fg=p.text, font=(ui, 11, "bold")).pack(anchor="w", pady=(0, 8))
        self._log_text = tk.Text(
            log_card.body,
            height=9,
            bg=p.surface_alt,
            fg=p.text_muted,
            relief="flat",
            bd=0,
            font=(mono, 9),
            padx=10,
            pady=8,
            wrap="word",
        )
        self._log_text.pack(fill="x")
        self._log_text.configure(state="disabled")

        if self._settings is not None:
            self.update_settings(self._settings)
        self.update_log(self._log_entries)

    def _switch_row(
        self,
        parent: tk.Misc,
        title: str,
        subtitle: str,
        initial: bool,
        callback: Callable[[bool], None],
    ) -> ToggleSwitch:
        p = self._palette
        ui = self._fonts["ui"]
        row = tk.Frame(parent, bg=p.surface)
        row.pack(fill="x", pady=6)
        left = tk.Frame(row, bg=p.surface)
        left.pack(side="left", fill="x", expand=True, padx=(0, 12))
        tk.Label(left, text=title, bg=p.surface, fg=p.text, font=(ui, 10)).pack(anchor="w")
        tk.Label(left, text=subtitle, bg=p.surface, fg=p.text_subtle, font=(ui, 8)).pack(anchor="w")
        sw = ToggleSwitch(row, p, initial=initial, on_toggle=callback)
        sw.pack(side="right")
        return sw

    def _spin_row(
        self,
        parent: tk.Misc,
        label: str,
        lo: int,
        hi: int,
        initial: int,
        callback: Callable[[int], None],
    ) -> tk.Spinbox:
        p = self._palette
        ui = self._fonts["ui"]
        row = tk.Frame(parent, bg=p.surface)
        row.pack(fill="x", pady=5)
        tk.Label(row, text=label, bg=p.surface, fg=p.text_muted, font=(ui, 9)).pack(side="left")
        var = tk.StringVar(value=str(initial))

        def _commit(*_args) -> None:
            try:
                val = max(lo, min(hi, int(float(var.get()))))
            except ValueError:
                return
            callback(val)

        spin = ttk.Spinbox(
            row, from_=lo, to=hi, textvariable=var, width=7, style="Modern.TSpinbox", command=_commit
        )
        spin.pack(side="right")
        spin.bind("<Return>", _commit)
        spin.bind("<FocusOut>", _commit)
        return spin

    def _update(self, **kwargs) -> None:
        if self._settings is None:
            return
        for k, v in kwargs.items():
            setattr(self._settings, k, v)
        self._on_settings_changed(self._settings)

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._build()

    def update_settings(self, settings: AppSettings) -> None:
        self._settings = settings
        self._adaptive_sw.set(settings.adaptive_polling, notify=False)
        self._dry_run_sw.set(settings.dry_run_mode, notify=False)
        self._poll_spin.set(int(round(settings.poll_interval_sec)))
        self._count_spin.set(settings.countdown_seconds)
        self._hyst_spin.set(settings.hysteresis_percent)
        self._cool_spin.set(settings.cooldown_seconds)

    def update_log(self, entries: Sequence[ActivityEntry]) -> None:
        self._log_entries = list(entries)
        lines = [f"[{e.timestamp}] {e.level.upper():<7} {e.message}" for e in self._log_entries[-60:]]
        text = "\n".join(reversed(lines)) if lines else "No activity recorded yet."
        if self._log_text.get("1.0", "end-1c") != text:
            self._log_text.configure(state="normal")
            self._log_text.delete("1.0", "end")
            self._log_text.insert("1.0", text)
            self._log_text.configure(state="disabled")
