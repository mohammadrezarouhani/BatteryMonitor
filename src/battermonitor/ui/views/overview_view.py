"""Overview dashboard view: hero gauge, KPIs, quick power mode, live chart, active rules."""

from __future__ import annotations

import tkinter as tk
from typing import Callable, Optional, Sequence

from battermonitor.domain.models import (
    AppSettings,
    BatteryInfo,
    BatteryStatus,
    PowerProfile,
    SystemCapabilities,
    TelemetrySample,
)
from battermonitor.ui.theme import ThemePalette, format_duration, status_color
from battermonitor.ui.widgets import CircularGauge, ModernButton, ModernCard, PillBadge, SparklineChart


class OverviewView(tk.Frame):
    """Primary dashboard focused on at-a-glance health, charge, and quick control."""

    def __init__(
        self,
        parent: tk.Misc,
        palette: ThemePalette,
        fonts: dict[str, str],
        on_set_profile: Callable[[PowerProfile], None],
        on_open_rules: Callable[[], None],
    ) -> None:
        super().__init__(parent, bg=palette.bg, bd=0)
        self._palette = palette
        self._fonts = fonts
        self._on_set_profile = on_set_profile
        self._on_open_rules = on_open_rules
        self._chart_metric = "percentage"  # "percentage" | "power"
        self._last_info: Optional[BatteryInfo] = None
        self._last_history: list[TelemetrySample] = []
        self._last_caps: Optional[SystemCapabilities] = None
        self._last_settings: Optional[AppSettings] = None
        self._build()

    def _build(self) -> None:
        for widget in self.winfo_children():
            widget.destroy()

        p = self._palette
        ui = self._fonts["ui"]
        self.configure(bg=p.bg)

        # Top row: Hero gauge + Right KPI grid & Quick Mode
        top = tk.Frame(self, bg=p.bg)
        top.pack(fill="x", pady=(0, 14))
        top.columnconfigure(0, weight=2, uniform="top")
        top.columnconfigure(1, weight=3, uniform="top")

        # Hero Card
        hero = ModernCard(top, p, padding=(20, 18))
        hero.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        hb = hero.body

        hero_hdr = tk.Frame(hb, bg=p.surface)
        hero_hdr.pack(fill="x")
        tk.Label(
            hero_hdr, text="Battery Status", bg=p.surface, fg=p.text_muted, font=(ui, 10, "bold")
        ).pack(side="left")
        self._ac_badge = PillBadge(hero_hdr, "Checking", p.text_muted, p.surface_alt, ui)
        self._ac_badge.pack(side="right")

        self._gauge = CircularGauge(hb, p, ui, size=188)
        self._gauge.pack(pady=(10, 6))

        self._hero_meta = tk.Label(
            hb,
            text="Reading hardware telemetry…",
            bg=p.surface,
            fg=p.text_muted,
            font=(ui, 9),
        )
        self._hero_meta.pack()

        # Right Column: 2x2 KPI grid + Power Mode Card
        right = tk.Frame(top, bg=p.bg)
        right.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        right.columnconfigure(0, weight=1, uniform="kpi")
        right.columnconfigure(1, weight=1, uniform="kpi")

        self._kpi_widgets: dict[str, tuple[tk.Label, tk.Label]] = {}
        kpi_defs = [
            ("health", "Battery Health", 0, 0),
            ("power", "Power Rate", 0, 1),
            ("voltage", "Voltage", 1, 0),
            ("eta", "Estimated Time", 1, 1),
        ]
        for key, label, r, c in kpi_defs:
            card = ModernCard(right, p, padding=(16, 13))
            card.grid(
                row=r,
                column=c,
                sticky="nsew",
                padx=(0 if c == 0 else 6, 6 if c == 0 else 0),
                pady=(0 if r == 0 else 8, 4 if r == 0 else 0),
            )
            tk.Label(
                card.body, text=label, bg=p.surface, fg=p.text_muted, font=(ui, 9, "bold")
            ).pack(anchor="w")
            val_lbl = tk.Label(
                card.body, text="—", bg=p.surface, fg=p.text, font=(ui, 20, "bold")
            )
            val_lbl.pack(anchor="w", pady=(4, 1))
            sub_lbl = tk.Label(
                card.body, text="", bg=p.surface, fg=p.text_subtle, font=(ui, 8)
            )
            sub_lbl.pack(anchor="w")
            self._kpi_widgets[key] = (val_lbl, sub_lbl)

        # Quick Power Mode Switcher
        mode_card = ModernCard(right, p, padding=(16, 13))
        mode_card.grid(row=2, column=0, columnspan=2, sticky="nsew", pady=(10, 0))
        mh = tk.Frame(mode_card.body, bg=p.surface)
        mh.pack(fill="x", pady=(0, 8))
        tk.Label(
            mh, text="Power Mode", bg=p.surface, fg=p.text_muted, font=(ui, 9, "bold")
        ).pack(side="left")
        self._mode_backend_lbl = tk.Label(
            mh, text="", bg=p.surface, fg=p.text_subtle, font=(ui, 8)
        )
        self._mode_backend_lbl.pack(side="right")

        btn_row = tk.Frame(mode_card.body, bg=p.surface)
        btn_row.pack(fill="x")
        self._profile_btns: dict[PowerProfile, ModernButton] = {}
        for idx, prof in enumerate((PowerProfile.POWER_SAVER, PowerProfile.BALANCED, PowerProfile.PERFORMANCE)):
            btn = ModernButton(
                btn_row,
                text=prof.label,
                command=lambda pr=prof: self._on_set_profile(pr),
                palette=p,
                font_family=ui,
                variant="secondary",
                pady=7,
            )
            btn.pack(side="left", fill="x", expand=True, padx=(0 if idx == 0 else 4, 0 if idx == 2 else 4))
            self._profile_btns[prof] = btn

        # Middle row: Live Telemetry Chart
        chart_card = ModernCard(self, p, padding=(18, 14))
        chart_card.pack(fill="both", expand=True, pady=(0, 14))
        ch = tk.Frame(chart_card.body, bg=p.surface)
        ch.pack(fill="x", pady=(0, 8))
        tk.Label(
            ch, text="Live Telemetry", bg=p.surface, fg=p.text, font=(ui, 11, "bold")
        ).pack(side="left")

        toggle_box = tk.Frame(ch, bg=p.surface)
        toggle_box.pack(side="right")
        self._pct_btn = ModernButton(
            toggle_box,
            text="Charge %",
            command=lambda: self._switch_metric("percentage"),
            palette=p,
            font_family=ui,
            variant="primary" if self._chart_metric == "percentage" else "secondary",
            padx=10,
            pady=4,
            font_size=8,
        )
        self._pct_btn.pack(side="left", padx=(0, 6))
        self._pwr_btn = ModernButton(
            toggle_box,
            text="Power (W)",
            command=lambda: self._switch_metric("power"),
            palette=p,
            font_family=ui,
            variant="primary" if self._chart_metric == "power" else "secondary",
            padx=10,
            pady=4,
            font_size=8,
        )
        self._pwr_btn.pack(side="left")

        self._chart = SparklineChart(chart_card.body, p, ui, height=168)
        self._chart.pack(fill="both", expand=True)

        # Bottom row: Active Rules Summary Strip
        rules_card = ModernCard(self, p, padding=(18, 12))
        rules_card.pack(fill="x")
        rh = tk.Frame(rules_card.body, bg=p.surface)
        rh.pack(fill="x")
        left_r = tk.Frame(rh, bg=p.surface)
        left_r.pack(side="left", fill="x", expand=True)
        tk.Label(
            left_r, text="Protection Rules", bg=p.surface, fg=p.text, font=(ui, 10, "bold")
        ).pack(anchor="w")
        self._rules_summary = tk.Label(
            left_r, text="Loading rules…", bg=p.surface, fg=p.text_muted, font=(ui, 9)
        )
        self._rules_summary.pack(anchor="w", pady=(2, 0))
        ModernButton(
            rh,
            text="Configure Rules →",
            command=self._on_open_rules,
            palette=p,
            font_family=ui,
            variant="secondary",
            padx=12,
            pady=6,
        ).pack(side="right")

        if self._last_info is not None:
            self.update_data(self._last_info, self._last_history, self._last_caps, self._last_settings)

    def _switch_metric(self, metric: str) -> None:
        if metric == self._chart_metric:
            return
        self._chart_metric = metric
        self._pct_btn.apply_theme(self._palette, "primary" if metric == "percentage" else "secondary")
        self._pwr_btn.apply_theme(self._palette, "primary" if metric == "power" else "secondary")
        self._render_chart()

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._build()

    def _render_chart(self) -> None:
        p = self._palette
        if self._chart_metric == "percentage":
            vals = [s.percentage for s in self._last_history if s.percentage is not None]
            color = p.success if (self._last_info and self._last_info.status == BatteryStatus.CHARGING) else p.accent
            self._chart.set_series(vals, "%", color, fixed_range=(0.0, 100.0))
        else:
            vals = [s.power_w for s in self._last_history if s.power_w is not None]
            self._chart.set_series(vals, "W", p.info, fixed_range=None)

    def update_data(
        self,
        info: BatteryInfo,
        history: Sequence[TelemetrySample],
        caps: Optional[SystemCapabilities],
        settings: Optional[AppSettings],
    ) -> None:
        self._last_info = info
        self._last_history = list(history)
        self._last_caps = caps
        self._last_settings = settings
        p = self._palette

        charging = info.status in {BatteryStatus.CHARGING, BatteryStatus.FULL}
        accent = status_color(p, info.percentage, charging)

        if not info.present:
            self._gauge.set_value(None, "No Battery", p.text_subtle, "AC")
            self._ac_badge.update_badge("AC Only", p.info, p.info_soft)
            self._hero_meta.configure(text="Desktop or battery not detected.")
        else:
            self._gauge.set_value(info.percentage, info.status.value, accent)
            if info.ac_online is True:
                self._ac_badge.update_badge("⚡ Plugged In", p.success, p.success_soft)
            elif info.ac_online is False:
                self._ac_badge.update_badge("On Battery", p.warning, p.warning_soft)
            else:
                self._ac_badge.update_badge("Unknown", p.text_muted, p.surface_alt)

            parts: list[str] = [info.device_name]
            if info.energy_now_wh is not None and info.energy_full_wh is not None:
                parts.append(f"{info.energy_now_wh:.1f} / {info.energy_full_wh:.1f} Wh")
            if info.technology and info.technology != "Unknown":
                parts.append(info.technology)
            self._hero_meta.configure(text="  •  ".join(parts))

        # KPIs
        hv, hs = self._kpi_widgets["health"]
        if info.health_percent is not None:
            hv.configure(text=f"{info.health_percent:.1f}%")
            hs.configure(text=f"Wear: {info.wear_percent:.1f}%" if info.wear_percent is not None else "")
            hv.configure(
                fg=p.success if info.health_percent >= 80 else (p.warning if info.health_percent >= 60 else p.danger)
            )
        else:
            hv.configure(text="—", fg=p.text)
            hs.configure(text="Design capacity unavailable")

        pv, ps = self._kpi_widgets["power"]
        if info.power_now_w is not None:
            pv.configure(text=f"{info.power_now_w:.1f} W")
            ps.configure(text=f"{info.current_now_a:.2f} A" if info.current_now_a is not None else info.status.value)
        else:
            pv.configure(text="0.0 W" if info.status == BatteryStatus.FULL else "—")
            ps.configure(text="Idle / not reported" if info.status == BatteryStatus.FULL else "Sensor unavailable")

        vv, vs = self._kpi_widgets["voltage"]
        if info.voltage_now_v is not None:
            vv.configure(text=f"{info.voltage_now_v:.2f} V")
            vs.configure(
                text=f"Min design: {info.voltage_min_design_v:.1f} V" if info.voltage_min_design_v else "Live cell voltage"
            )
        elif info.voltage_min_design_v is not None:
            vv.configure(text=f"{info.voltage_min_design_v:.2f} V")
            vs.configure(text="Design nominal voltage")
        else:
            vv.configure(text="—")
            vs.configure(text="Unavailable")

        ev, es = self._kpi_widgets["eta"]
        if info.status == BatteryStatus.DISCHARGING and info.time_to_empty_min:
            ev.configure(text=format_duration(info.time_to_empty_min))
            es.configure(text="Remaining until empty")
        elif info.status == BatteryStatus.CHARGING and info.time_to_full_min:
            ev.configure(text=format_duration(info.time_to_full_min))
            es.configure(text="Until full charge")
        elif info.status == BatteryStatus.FULL:
            ev.configure(text="Full")
            es.configure(text="Connected to AC power")
        else:
            ev.configure(text="—")
            es.configure(text="Needs active draw rate")

        # Power mode buttons
        if caps is not None:
            self._mode_backend_lbl.configure(
                text=f"via {caps.profile_backend}  •  remembers AC & battery",
                fg=p.text_subtle,
            )
        for prof, btn in self._profile_btns.items():
            supported = caps is None or (caps.can_set_power_profile and prof in caps.available_profiles)
            btn.configure(state="normal" if supported else "disabled")
            btn.apply_theme(p, variant="primary" if info.power_profile == prof else "secondary")

        # Active rules summary
        if settings is not None:
            enabled = [r for r in settings.rules if r.enabled]
            if not settings.auto_evaluate_rules:
                self._rules_summary.configure(text="Automation paused globally.", fg=p.warning)
            elif not enabled:
                self._rules_summary.configure(text="No rules enabled. Enable hibernate/shutdown rules to protect your battery.", fg=p.text_muted)
            else:
                mode_note = " (Dry Run)" if settings.dry_run_mode else ""
                preview = "  •  ".join(f"{r.name} ({r.threshold}%)" for r in enabled[:3])
                extra = f"  +{len(enabled) - 3} more" if len(enabled) > 3 else ""
                self._rules_summary.configure(text=f"{len(enabled)} active{mode_note}: {preview}{extra}", fg=p.text_muted)

        self._render_chart()
