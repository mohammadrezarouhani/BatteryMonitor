"""Detailed hardware, capacity, electrical, and diagnostics inspector view."""

from __future__ import annotations

import tkinter as tk
from typing import Callable, Optional

from battermonitor.domain.models import BatteryInfo, SystemCapabilities
from battermonitor.ui.theme import ThemePalette, bind_mousewheel
from battermonitor.ui.widgets import HorizontalBar, ModernButton, ModernCard, PillBadge


class DetailsView(tk.Frame):
    """Displays every available battery property in clean categorized cards."""

    def __init__(
        self,
        parent: tk.Misc,
        palette: ThemePalette,
        fonts: dict[str, str],
        on_copy_report: Callable[[], None],
    ) -> None:
        super().__init__(parent, bg=palette.bg, bd=0)
        self._palette = palette
        self._fonts = fonts
        self._on_copy_report = on_copy_report
        self._last_info: Optional[BatteryInfo] = None
        self._last_caps: Optional[SystemCapabilities] = None
        self._build()

    def _build(self) -> None:
        for w in self.winfo_children():
            w.destroy()

        p = self._palette
        ui = self._fonts["ui"]
        mono = self._fonts["mono"]
        self.configure(bg=p.bg)

        # Scrollable canvas wrapper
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

        # Header action row
        hdr = tk.Frame(inner, bg=p.bg)
        hdr.pack(fill="x", pady=(0, 12))
        tk.Label(
            hdr, text="Complete Battery & System Diagnostics", bg=p.bg, fg=p.text_muted, font=(ui, 10)
        ).pack(side="left")
        ModernButton(
            hdr,
            text="Copy Diagnostic Report",
            command=self._on_copy_report,
            palette=p,
            font_family=ui,
            variant="secondary",
            padx=12,
            pady=5,
        ).pack(side="right")

        # Health comparison bar card
        health_card = ModernCard(inner, p, padding=(18, 14))
        health_card.pack(fill="x", pady=(0, 12))
        hh = tk.Frame(health_card.body, bg=p.surface)
        hh.pack(fill="x")
        tk.Label(hh, text="Full-Charge Capacity vs. Design Capacity", bg=p.surface, fg=p.text, font=(ui, 10, "bold")).pack(side="left")
        self._health_badge = PillBadge(hh, "—", p.text_muted, p.surface_alt, ui)
        self._health_badge.pack(side="right")

        self._health_bar = HorizontalBar(health_card.body, p, height=12, bg_override=p.surface)
        self._health_bar.pack(fill="x", pady=(10, 6))
        self._health_caption = tk.Label(
            health_card.body, text="Reading capacity metrics…", bg=p.surface, fg=p.text_muted, font=(ui, 9)
        )
        self._health_caption.pack(anchor="w")

        # Two-column grid of structured info cards
        grid = tk.Frame(inner, bg=p.bg)
        grid.pack(fill="x", pady=(0, 12))
        grid.columnconfigure(0, weight=1, uniform="det")
        grid.columnconfigure(1, weight=1, uniform="det")

        self._value_labels: dict[str, tk.Label] = {}
        sections = [
            (
                "Hardware Identity",
                0,
                0,
                [
                    ("device_name", "Device Name"),
                    ("manufacturer", "Manufacturer"),
                    ("model_name", "Model"),
                    ("serial_number", "Serial Number"),
                    ("technology", "Chemistry / Tech"),
                    ("source", "Data Source"),
                ],
            ),
            (
                "Capacity & Longevity",
                0,
                1,
                [
                    ("energy_now", "Current Energy"),
                    ("energy_full", "Full Charge Capacity"),
                    ("energy_design", "Design Capacity"),
                    ("health_pct", "Battery Health"),
                    ("wear_pct", "Wear Level"),
                    ("cycle_count", "Cycle Count"),
                ],
            ),
            (
                "Electrical Telemetry",
                1,
                0,
                [
                    ("status", "Charge Status"),
                    ("ac_online", "AC Adapter"),
                    ("voltage_now", "Live Voltage"),
                    ("voltage_design", "Min Design Voltage"),
                    ("power_now", "Power Draw / Charge Rate"),
                    ("current_now", "Current"),
                    ("temperature", "Temperature"),
                    ("capacity_level", "Capacity Level"),
                ],
            ),
            (
                "OS & Power Capabilities",
                1,
                1,
                [
                    ("os_name", "Operating System"),
                    ("profile_backend", "Power Profile Tool"),
                    ("active_profile", "Active Profile"),
                    ("can_suspend", "Suspend / Sleep"),
                    ("can_hibernate", "Hibernation"),
                    ("hibernate_note", "Hibernate Note"),
                    ("can_threshold", "Charge Limit Control"),
                    ("threshold_note", "Charge Limit Note"),
                ],
            ),
        ]

        for title, r, c, fields in sections:
            card = ModernCard(grid, p, padding=(16, 14))
            card.grid(
                row=r,
                column=c,
                sticky="nsew",
                padx=(0 if c == 0 else 6, 6 if c == 0 else 0),
                pady=(0 if r == 0 else 10, 0),
            )
            tk.Label(card.body, text=title, bg=p.surface, fg=p.text, font=(ui, 10, "bold")).pack(anchor="w", pady=(0, 8))
            for key, label in fields:
                row = tk.Frame(card.body, bg=p.surface)
                row.pack(fill="x", pady=3)
                tk.Label(row, text=label, bg=p.surface, fg=p.text_muted, font=(ui, 9)).pack(side="left")
                val = tk.Label(row, text="—", bg=p.surface, fg=p.text, font=(ui, 9, "bold"), justify="right", wraplength=210)
                val.pack(side="right", anchor="e")
                self._value_labels[key] = val

        # Raw properties card
        raw_card = ModernCard(inner, p, padding=(16, 14))
        raw_card.pack(fill="x", pady=(0, 8))
        tk.Label(raw_card.body, text="Raw Sensor Fields", bg=p.surface, fg=p.text, font=(ui, 10, "bold")).pack(anchor="w", pady=(0, 6))
        self._raw_text = tk.Text(
            raw_card.body,
            height=9,
            bg=p.surface_alt,
            fg=p.text_muted,
            insertbackground=p.text,
            relief="flat",
            bd=0,
            font=(mono, 9),
            padx=10,
            pady=8,
            wrap="none",
        )
        self._raw_text.pack(fill="x")
        self._raw_text.configure(state="disabled")

        if self._last_info is not None:
            self.update_data(self._last_info, self._last_caps)

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._build()

    def _set(self, key: str, value: str, color: Optional[str] = None) -> None:
        lbl = self._value_labels.get(key)
        if lbl is not None:
            fg = color or self._palette.text
            if lbl.cget("text") != value or lbl.cget("fg") != fg:
                lbl.configure(text=value, fg=fg)

    def update_data(self, info: BatteryInfo, caps: Optional[SystemCapabilities]) -> None:
        self._last_info = info
        self._last_caps = caps
        p = self._palette

        if info.health_percent is not None:
            hc = p.success if info.health_percent >= 80 else (p.warning if info.health_percent >= 60 else p.danger)
            hb = p.success_soft if info.health_percent >= 80 else (p.warning_soft if info.health_percent >= 60 else p.danger_soft)
            label = "Healthy" if info.health_percent >= 80 else ("Aging" if info.health_percent >= 60 else "Replace Soon")
            self._health_badge.update_badge(f"{label} • {info.health_percent:.1f}%", hc, hb)
            self._health_bar.set_value(info.health_percent / 100.0, hc)
            if info.energy_full_wh is not None and info.energy_full_design_wh is not None:
                self._health_caption.configure(
                    text=f"Retains {info.energy_full_wh:.2f} Wh out of {info.energy_full_design_wh:.2f} Wh original design capacity ({info.wear_percent:.1f}% wear)."
                )
        else:
            self._health_badge.update_badge("Unknown", p.text_muted, p.surface_alt)
            self._health_bar.set_value(0.0, p.text_subtle)
            self._health_caption.configure(text="Battery design capacity is not reported by hardware.")

        self._set("device_name", info.device_name)
        self._set("manufacturer", info.manufacturer)
        self._set("model_name", info.model_name)
        self._set("serial_number", info.serial_number)
        self._set("technology", info.technology)
        self._set("source", info.source.replace("/sys/class/power_supply/", "sysfs/"))

        self._set("energy_now", f"{info.energy_now_wh:.2f} Wh" if info.energy_now_wh is not None else "—")
        self._set("energy_full", f"{info.energy_full_wh:.2f} Wh" if info.energy_full_wh is not None else "—")
        self._set("energy_design", f"{info.energy_full_design_wh:.2f} Wh" if info.energy_full_design_wh is not None else "—")
        self._set("health_pct", f"{info.health_percent:.1f}%" if info.health_percent is not None else "—")
        self._set("wear_pct", f"{info.wear_percent:.1f}%" if info.wear_percent is not None else "—")
        self._set("cycle_count", str(info.cycle_count) if info.cycle_count and info.cycle_count > 0 else ("0 (or N/A)" if info.cycle_count == 0 else "—"))

        self._set("status", info.status.value)
        ac_text = "Connected" if info.ac_online is True else ("Disconnected" if info.ac_online is False else "Unknown")
        self._set("ac_online", ac_text, p.success if info.ac_online else p.warning if info.ac_online is False else p.text_muted)
        self._set("voltage_now", f"{info.voltage_now_v:.3f} V" if info.voltage_now_v is not None else "—")
        self._set("voltage_design", f"{info.voltage_min_design_v:.3f} V" if info.voltage_min_design_v is not None else "—")
        self._set("power_now", f"{info.power_now_w:.2f} W" if info.power_now_w is not None else "—")
        self._set("current_now", f"{info.current_now_a:.3f} A" if info.current_now_a is not None else "—")
        self._set("temperature", f"{info.temperature_c:.1f} °C" if info.temperature_c is not None else "Not reported")
        self._set("capacity_level", info.capacity_level or "—")

        if caps is not None:
            self._set("os_name", caps.os_name)
            self._set("profile_backend", caps.profile_backend)
            self._set("active_profile", info.power_profile.label)
            self._set("can_suspend", "Available" if caps.can_suspend else "Unavailable", p.success if caps.can_suspend else p.danger)
            self._set("can_hibernate", "Available" if caps.can_hibernate else "Unavailable", p.success if caps.can_hibernate else p.warning)
            self._set("hibernate_note", caps.hibernate_note or "—", p.text_muted)
            self._set("can_threshold", "Supported" if caps.can_set_charge_threshold else "Not supported", p.success if caps.can_set_charge_threshold else p.warning)
            self._set("threshold_note", caps.charge_threshold_note or "—", p.text_muted)

        raw_lines = [f"{k:<32} = {v}" for k, v in sorted(info.raw_fields.items())]
        content = "\n".join(raw_lines) if raw_lines else "No raw fields reported."
        if self._raw_text.get("1.0", "end-1c") != content:
            self._raw_text.configure(state="normal")
            self._raw_text.delete("1.0", "end")
            self._raw_text.insert("1.0", content)
            self._raw_text.configure(state="disabled")
