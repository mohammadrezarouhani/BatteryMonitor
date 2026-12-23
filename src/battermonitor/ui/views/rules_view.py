"""Rules & Power Modes view: profile switching, hibernate/shutdown rules, charge limit."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

from battermonitor.domain.models import (
    AppSettings,
    BatteryInfo,
    BatteryRule,
    PowerProfile,
    RuleAction,
    RuleTriggerMode,
    SystemCapabilities,
)
from battermonitor.ui.theme import ThemePalette, bind_mousewheel
from battermonitor.ui.widgets import ModernButton, ModernCard, PillBadge, ToggleSwitch


class RuleEditorDialog(tk.Toplevel):
    """Clean modal dialog to create or edit a BatteryRule."""

    def __init__(
        self,
        parent: tk.Misc,
        palette: ThemePalette,
        font_family: str,
        existing: Optional[BatteryRule],
        on_save: Callable[[BatteryRule], None],
    ) -> None:
        super().__init__(parent)
        self._palette = palette
        self._existing = existing
        self._on_save = on_save

        self.title("Edit Battery Rule" if existing else "Add Battery Rule")
        self.configure(bg=palette.surface)
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())

        wrap = tk.Frame(self, bg=palette.surface, padx=24, pady=20)
        wrap.pack(fill="both", expand=True)

        tk.Label(
            wrap,
            text="Edit Rule" if existing else "Create Automation Rule",
            bg=palette.surface,
            fg=palette.text,
            font=(font_family, 14, "bold"),
        ).pack(anchor="w", pady=(0, 14))

        # Name
        tk.Label(wrap, text="Rule Name", bg=palette.surface, fg=palette.text_muted, font=(font_family, 9, "bold")).pack(anchor="w")
        self._name_var = tk.StringVar(value=existing.name if existing else "Custom Battery Rule")
        name_entry = tk.Entry(
            wrap,
            textvariable=self._name_var,
            bg=palette.surface_alt,
            fg=palette.text,
            insertbackground=palette.text,
            relief="flat",
            highlightthickness=1,
            highlightbackground=palette.border,
            font=(font_family, 10),
        )
        name_entry.pack(fill="x", pady=(4, 12), ipady=6)

        # Trigger condition
        tk.Label(wrap, text="Condition", bg=palette.surface, fg=palette.text_muted, font=(font_family, 9, "bold")).pack(anchor="w")
        self._trigger_map = {m.label: m for m in RuleTriggerMode}
        init_trigger = (existing.trigger_mode if existing else RuleTriggerMode.DISCHARGING_BELOW).label
        self._trigger_var = tk.StringVar(value=init_trigger)
        trigger_cb = ttk.Combobox(
            wrap,
            textvariable=self._trigger_var,
            values=list(self._trigger_map.keys()),
            state="readonly",
            style="Modern.TCombobox",
        )
        trigger_cb.pack(fill="x", pady=(4, 12))
        trigger_cb.bind("<<ComboboxSelected>>", lambda _e: self._sync_visibility())

        # Threshold
        self._thresh_frame = tk.Frame(wrap, bg=palette.surface)
        self._thresh_frame.pack(fill="x", pady=(0, 12))
        th_top = tk.Frame(self._thresh_frame, bg=palette.surface)
        th_top.pack(fill="x")
        tk.Label(th_top, text="Battery Threshold", bg=palette.surface, fg=palette.text_muted, font=(font_family, 9, "bold")).pack(side="left")
        self._thresh_var = tk.IntVar(value=existing.threshold if existing else 20)
        self._thresh_lbl = tk.Label(
            th_top, text=f"{self._thresh_var.get()}%", bg=palette.surface, fg=palette.accent, font=(font_family, 10, "bold")
        )
        self._thresh_lbl.pack(side="right")
        scale = ttk.Scale(
            self._thresh_frame,
            from_=5,
            to=95,
            orient="horizontal",
            style="Modern.Horizontal.TScale",
            command=self._on_scale,
        )
        scale.set(self._thresh_var.get())
        scale.pack(fill="x", pady=(6, 0))

        # Action
        tk.Label(wrap, text="Action", bg=palette.surface, fg=palette.text_muted, font=(font_family, 9, "bold")).pack(anchor="w")
        self._action_map = {a.label: a for a in RuleAction}
        init_action = (existing.action if existing else RuleAction.HIBERNATE).label
        self._action_var = tk.StringVar(value=init_action)
        action_cb = ttk.Combobox(
            wrap,
            textvariable=self._action_var,
            values=list(self._action_map.keys()),
            state="readonly",
            style="Modern.TCombobox",
        )
        action_cb.pack(fill="x", pady=(4, 12))
        action_cb.bind("<<ComboboxSelected>>", lambda _e: self._sync_visibility())

        # Target profile (for SET_PROFILE action)
        self._prof_frame = tk.Frame(wrap, bg=palette.surface)
        self._prof_frame.pack(fill="x", pady=(0, 12))
        tk.Label(self._prof_frame, text="Target Power Mode", bg=palette.surface, fg=palette.text_muted, font=(font_family, 9, "bold")).pack(anchor="w")
        self._prof_map = {
            p.label: p for p in (PowerProfile.POWER_SAVER, PowerProfile.BALANCED, PowerProfile.PERFORMANCE)
        }
        init_prof = (existing.target_profile if existing else PowerProfile.POWER_SAVER).label
        self._prof_var = tk.StringVar(value=init_prof)
        ttk.Combobox(
            self._prof_frame,
            textvariable=self._prof_var,
            values=list(self._prof_map.keys()),
            state="readonly",
            style="Modern.TCombobox",
        ).pack(fill="x", pady=(4, 0))

        # Safety confirmation switch
        self._confirm_row = tk.Frame(wrap, bg=palette.surface)
        self._confirm_row.pack(fill="x", pady=(0, 16))
        tk.Label(
            self._confirm_row,
            text="Show cancellable countdown before executing",
            bg=palette.surface,
            fg=palette.text_muted,
            font=(font_family, 9),
        ).pack(side="left")
        self._confirm_sw = ToggleSwitch(
            self._confirm_row,
            palette,
            initial=existing.require_confirmation if existing else True,
        )
        self._confirm_sw.pack(side="right")

        btns = tk.Frame(wrap, bg=palette.surface)
        btns.pack(fill="x", pady=(6, 0))
        ModernButton(btns, "Save Rule", self._save, palette, font_family, variant="primary").pack(side="right")
        ModernButton(btns, "Cancel", self.destroy, palette, font_family, variant="secondary").pack(side="right", padx=(0, 8))

        self._sync_visibility()
        self.update_idletasks()
        w = max(430, self.winfo_reqwidth())
        h = self.winfo_reqheight()
        px, py = parent.winfo_rootx(), parent.winfo_rooty()
        pw, ph = parent.winfo_width(), parent.winfo_height()
        self.geometry(f"{w}x{h}+{px + max(0, (pw - w) // 2)}+{py + max(0, (ph - h) // 2)}")
        self.grab_set()

    def _on_scale(self, raw: str) -> None:
        val = int(round(float(raw)))
        self._thresh_var.set(val)
        self._thresh_lbl.configure(text=f"{val}%")

    def _sync_visibility(self) -> None:
        trig = self._trigger_map.get(self._trigger_var.get(), RuleTriggerMode.DISCHARGING_BELOW)
        act = self._action_map.get(self._action_var.get(), RuleAction.NOTIFY)
        if trig in {RuleTriggerMode.DISCHARGING_BELOW, RuleTriggerMode.CHARGING_ABOVE}:
            self._thresh_frame.pack(fill="x", pady=(0, 12), before=self._confirm_row)
        else:
            self._thresh_frame.pack_forget()
        if act == RuleAction.SET_PROFILE:
            self._prof_frame.pack(fill="x", pady=(0, 12), before=self._confirm_row)
        else:
            self._prof_frame.pack_forget()
        if act.is_destructive:
            self._confirm_row.pack(fill="x", pady=(0, 16))
        else:
            self._confirm_row.pack_forget()

    def _save(self) -> None:
        name = self._name_var.get().strip() or "Battery Rule"
        trigger = self._trigger_map.get(self._trigger_var.get(), RuleTriggerMode.DISCHARGING_BELOW)
        action = self._action_map.get(self._action_var.get(), RuleAction.NOTIFY)
        profile = self._prof_map.get(self._prof_var.get(), PowerProfile.POWER_SAVER)
        rule = BatteryRule(
            id=self._existing.id if self._existing else None or "",
            name=name,
            trigger_mode=trigger,
            threshold=int(self._thresh_var.get()),
            action=action,
            target_profile=profile,
            enabled=self._existing.enabled if self._existing else True,
            require_confirmation=self._confirm_sw.get() if action.is_destructive else False,
        )
        if not rule.id:
            rule = BatteryRule(
                name=name,
                trigger_mode=trigger,
                threshold=int(self._thresh_var.get()),
                action=action,
                target_profile=profile,
                enabled=True,
                require_confirmation=self._confirm_sw.get() if action.is_destructive else False,
            )
        self.destroy()
        self._on_save(rule)


class RulesView(tk.Frame):
    """Manage power modes, charge thresholds, and hibernation/shutdown automation rules."""

    def __init__(
        self,
        parent: tk.Misc,
        palette: ThemePalette,
        fonts: dict[str, str],
        on_set_profile: Callable[[PowerProfile], None],
        on_set_charge_limit: Callable[[int], None],
        on_settings_changed: Callable[[AppSettings], None],
        on_test_rule: Callable[[BatteryRule], None],
    ) -> None:
        super().__init__(parent, bg=palette.bg, bd=0)
        self._palette = palette
        self._fonts = fonts
        self._on_set_profile = on_set_profile
        self._on_set_charge_limit = on_set_charge_limit
        self._on_settings_changed = on_settings_changed
        self._on_test_rule = on_test_rule
        self._settings: Optional[AppSettings] = None
        self._caps: Optional[SystemCapabilities] = None
        self._info: Optional[BatteryInfo] = None
        self._build()

    def _build(self) -> None:
        for w in self.winfo_children():
            w.destroy()

        p = self._palette
        ui = self._fonts["ui"]
        self.configure(bg=p.bg)

        canvas = tk.Canvas(self, bg=p.bg, bd=0, highlightthickness=0)
        vsb = tk.Scrollbar(self, orient="vertical", command=canvas.yview, bg=p.surface_alt, troughcolor=p.bg, bd=0)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        self._inner = tk.Frame(canvas, bg=p.bg)
        win_id = canvas.create_window((0, 0), window=self._inner, anchor="nw")
        self._inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win_id, width=e.width))
        bind_mousewheel(canvas, self._inner)

        # Section 1: Power Mode Cards
        tk.Label(self._inner, text="System Power Mode", bg=p.bg, fg=p.text, font=(ui, 12, "bold")).pack(anchor="w")
        tk.Label(
            self._inner,
            text="Switch between efficiency and performance profiles immediately.",
            bg=p.bg,
            fg=p.text_muted,
            font=(ui, 9),
        ).pack(anchor="w", pady=(2, 10))

        mode_grid = tk.Frame(self._inner, bg=p.bg)
        mode_grid.pack(fill="x", pady=(0, 16))
        self._mode_cards: dict[PowerProfile, tuple[ModernCard, PillBadge, ModernButton]] = {}
        for idx, prof in enumerate((PowerProfile.POWER_SAVER, PowerProfile.BALANCED, PowerProfile.PERFORMANCE)):
            mode_grid.columnconfigure(idx, weight=1, uniform="mode")
            card = ModernCard(mode_grid, p, padding=(16, 14))
            card.grid(row=0, column=idx, sticky="nsew", padx=(0 if idx == 0 else 6, 0 if idx == 2 else 6))
            hdr = tk.Frame(card.body, bg=p.surface)
            hdr.pack(fill="x")
            tk.Label(hdr, text=prof.label, bg=p.surface, fg=p.text, font=(ui, 11, "bold")).pack(side="left")
            badge = PillBadge(hdr, "Inactive", p.text_subtle, p.surface_alt, ui, size=8)
            badge.pack(side="right")
            tk.Label(
                card.body,
                text=prof.description,
                bg=p.surface,
                fg=p.text_muted,
                font=(ui, 9),
                wraplength=200,
                justify="left",
            ).pack(anchor="w", pady=(6, 12))
            btn = ModernButton(
                card.body,
                text="Activate",
                command=lambda pr=prof: self._on_set_profile(pr),
                palette=p,
                font_family=ui,
                variant="secondary",
                pady=6,
            )
            btn.pack(fill="x")
            self._mode_cards[prof] = (card, badge, btn)

        # Section 2: Hardware Charge Limit
        self._limit_card = ModernCard(self._inner, p, padding=(18, 14))
        self._limit_card.pack(fill="x", pady=(0, 16))
        lh = tk.Frame(self._limit_card.body, bg=p.surface)
        lh.pack(fill="x")
        tk.Label(lh, text="Battery Charge Limit", bg=p.surface, fg=p.text, font=(ui, 11, "bold")).pack(side="left")
        self._limit_badge = PillBadge(lh, "Checking", p.text_muted, p.surface_alt, ui, size=8)
        self._limit_badge.pack(side="right")

        self._limit_note = tk.Label(
            self._limit_card.body,
            text="",
            bg=p.surface,
            fg=p.text_muted,
            font=(ui, 9),
            wraplength=760,
            justify="left",
        )
        self._limit_note.pack(anchor="w", pady=(4, 10))

        limit_ctrl = tk.Frame(self._limit_card.body, bg=p.surface)
        limit_ctrl.pack(fill="x")
        self._limit_var = tk.IntVar(value=80)
        self._limit_val_lbl = tk.Label(
            limit_ctrl, text="80%", bg=p.surface, fg=p.text, font=(ui, 11, "bold"), width=5
        )
        self._limit_scale = ttk.Scale(
            limit_ctrl,
            from_=50,
            to=100,
            orient="horizontal",
            style="Modern.Horizontal.TScale",
            command=lambda v: self._limit_val_lbl.configure(text=f"{int(round(float(v)))}%"),
        )
        self._limit_scale.set(80)
        self._limit_scale.pack(side="left", fill="x", expand=True, padx=(0, 12))
        self._limit_val_lbl.pack(side="left", padx=(0, 10))
        self._limit_apply_btn = ModernButton(
            limit_ctrl,
            text="Apply Limit",
            command=lambda: self._on_set_charge_limit(int(round(self._limit_scale.get()))),
            palette=p,
            font_family=ui,
            variant="primary",
        )
        self._limit_apply_btn.pack(side="right")

        # Section 3: Automation Rules Header
        rh = tk.Frame(self._inner, bg=p.bg)
        rh.pack(fill="x", pady=(4, 8))
        r_left = tk.Frame(rh, bg=p.bg)
        r_left.pack(side="left")
        tk.Label(r_left, text="Battery Restrictions & Automation Rules", bg=p.bg, fg=p.text, font=(ui, 12, "bold")).pack(anchor="w")
        tk.Label(
            r_left,
            text="Automatically notify, switch power mode, suspend, hibernate, or shut down at chosen percentages.",
            bg=p.bg,
            fg=p.text_muted,
            font=(ui, 9),
        ).pack(anchor="w", pady=(2, 0))

        r_right = tk.Frame(rh, bg=p.bg)
        r_right.pack(side="right")
        tk.Label(r_right, text="Rules Active", bg=p.bg, fg=p.text_muted, font=(ui, 9, "bold")).pack(side="left", padx=(0, 6))
        self._master_sw = ToggleSwitch(
            r_right, p, initial=True, on_toggle=self._on_master_toggle, bg_override=p.bg
        )
        self._master_sw.pack(side="left", padx=(0, 12))
        ModernButton(
            r_right,
            text="+ Add Rule",
            command=self._open_add_dialog,
            palette=p,
            font_family=ui,
            variant="primary",
        ).pack(side="left")

        # Hibernate warning banner (shown dynamically if OS lacks hibernation)
        self._hib_banner = tk.Frame(self._inner, bg=p.warning_soft, highlightbackground=p.warning, highlightthickness=1)
        self._hib_banner_lbl = tk.Label(
            self._hib_banner,
            text="",
            bg=p.warning_soft,
            fg=p.warning,
            font=(ui, 9),
            justify="left",
            wraplength=760,
            padx=12,
            pady=8,
        )
        self._hib_banner_lbl.pack(anchor="w", fill="x")

        # Rules container
        self._rules_list = tk.Frame(self._inner, bg=p.bg)
        self._rules_list.pack(fill="x", pady=(6, 16))

        if self._settings is not None:
            self.update_data(self._info, self._caps, self._settings)

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._build()

    def _on_master_toggle(self, enabled: bool) -> None:
        if self._settings is None:
            return
        self._settings.auto_evaluate_rules = enabled
        self._on_settings_changed(self._settings)

    def _open_add_dialog(self) -> None:
        RuleEditorDialog(self, self._palette, self._fonts["ui"], None, self._upsert_rule)

    def _open_edit_dialog(self, rule: BatteryRule) -> None:
        RuleEditorDialog(self, self._palette, self._fonts["ui"], rule, self._upsert_rule)

    def _upsert_rule(self, updated: BatteryRule) -> None:
        if self._settings is None:
            return
        for idx, existing in enumerate(self._settings.rules):
            if existing.id == updated.id:
                self._settings.rules[idx] = updated
                break
        else:
            self._settings.rules.append(updated)
        self._on_settings_changed(self._settings)
        self._render_rules()

    def _toggle_rule(self, rule_id: str, enabled: bool) -> None:
        if self._settings is None:
            return
        for r in self._settings.rules:
            if r.id == rule_id:
                r.enabled = enabled
                break
        self._on_settings_changed(self._settings)

    def _delete_rule(self, rule_id: str) -> None:
        if self._settings is None:
            return
        self._settings.rules = [r for r in self._settings.rules if r.id != rule_id]
        self._on_settings_changed(self._settings)
        self._render_rules()

    def _render_rules(self) -> None:
        for w in self._rules_list.winfo_children():
            w.destroy()
        p = self._palette
        ui = self._fonts["ui"]
        if self._settings is None:
            return

        if not self._settings.rules:
            empty = ModernCard(self._rules_list, p, padding=(20, 20))
            empty.pack(fill="x")
            tk.Label(
                empty.body,
                text="No battery rules configured. Click '+ Add Rule' to create one.",
                bg=p.surface,
                fg=p.text_muted,
                font=(ui, 10),
            ).pack()
            return

        for rule in self._settings.rules:
            card = ModernCard(self._rules_list, p, padding=(16, 12))
            card.pack(fill="x", pady=(0, 8))
            row = tk.Frame(card.body, bg=p.surface)
            row.pack(fill="x")

            left = tk.Frame(row, bg=p.surface)
            left.pack(side="left", fill="x", expand=True)

            title_row = tk.Frame(left, bg=p.surface)
            title_row.pack(anchor="w")
            tk.Label(title_row, text=rule.name, bg=p.surface, fg=p.text, font=(ui, 10, "bold")).pack(side="left")

            if rule.action == RuleAction.SHUTDOWN:
                b_fg, b_bg = p.danger, p.danger_soft
            elif rule.action == RuleAction.HIBERNATE:
                b_fg, b_bg = p.warning, p.warning_soft
            elif rule.action == RuleAction.SUSPEND:
                b_fg, b_bg = p.info, p.info_soft
            else:
                b_fg, b_bg = p.accent, p.accent_soft
            PillBadge(title_row, rule.action.label, b_fg, b_bg, ui, size=8).pack(side="left", padx=(8, 0))

            if rule.action == RuleAction.HIBERNATE and self._caps and not self._caps.can_hibernate:
                PillBadge(title_row, "OS Unavailable", p.warning, p.warning_soft, ui, size=8).pack(side="left", padx=(6, 0))

            tk.Label(left, text=rule.describe(), bg=p.surface, fg=p.text_muted, font=(ui, 9)).pack(anchor="w", pady=(3, 0))

            right = tk.Frame(row, bg=p.surface)
            right.pack(side="right")

            ModernButton(
                right,
                text="Test",
                command=lambda r=rule: self._on_test_rule(r),
                palette=p,
                font_family=ui,
                variant="secondary",
                padx=10,
                pady=4,
                font_size=8,
            ).pack(side="left", padx=(0, 6))
            ModernButton(
                right,
                text="Edit",
                command=lambda r=rule: self._open_edit_dialog(r),
                palette=p,
                font_family=ui,
                variant="secondary",
                padx=10,
                pady=4,
                font_size=8,
            ).pack(side="left", padx=(0, 6))
            ModernButton(
                right,
                text="Delete",
                command=lambda rid=rule.id: self._delete_rule(rid),
                palette=p,
                font_family=ui,
                variant="ghost",
                padx=8,
                pady=4,
                font_size=8,
            ).pack(side="left", padx=(0, 10))
            ToggleSwitch(
                right,
                p,
                initial=rule.enabled,
                on_toggle=lambda val, rid=rule.id: self._toggle_rule(rid, val),
            ).pack(side="left")

    def update_data(
        self,
        info: Optional[BatteryInfo],
        caps: Optional[SystemCapabilities],
        settings: AppSettings,
    ) -> None:
        self._info = info
        self._caps = caps
        first_render = self._settings is None or [r.to_dict() for r in self._settings.rules] != [r.to_dict() for r in settings.rules]
        self._settings = settings
        p = self._palette

        self._master_sw.set(settings.auto_evaluate_rules, notify=False)

        # Update power mode cards
        active_prof = info.power_profile if info else PowerProfile.UNKNOWN
        for prof, (_card, badge, btn) in self._mode_cards.items():
            supported = caps is None or (caps.can_set_power_profile and prof in caps.available_profiles)
            if prof == active_prof:
                badge.update_badge("Active", p.success, p.success_soft)
                btn.configure(text="Active", state="normal" if supported else "disabled")
                btn.apply_theme(p, variant="primary")
            else:
                badge.update_badge("Available" if supported else "Unavailable", p.text_muted if supported else p.text_subtle, p.surface_alt)
                btn.configure(text="Activate", state="normal" if supported else "disabled")
                btn.apply_theme(p, variant="secondary")

        # Update charge limit card
        if caps is not None and caps.can_set_charge_threshold:
            self._limit_badge.update_badge("Supported", p.success, p.success_soft)
            self._limit_note.configure(text=caps.charge_threshold_note)
            self._limit_scale.configure(state="normal")
            self._limit_apply_btn.configure(state="normal")
            if info and info.charge_control_end is not None:
                self._limit_scale.set(info.charge_control_end)
                self._limit_val_lbl.configure(text=f"{info.charge_control_end}%")
        elif caps is not None:
            self._limit_badge.update_badge("Firmware Limited", p.warning, p.warning_soft)
            self._limit_note.configure(text=caps.charge_threshold_note)
            self._limit_scale.configure(state="disabled")
            self._limit_apply_btn.configure(state="disabled")

        # Hibernate warning banner
        if caps is not None and not caps.can_hibernate:
            self._hib_banner_lbl.configure(
                text=f"ℹ  Hibernation note: {caps.hibernate_note}  You can still configure a Shutdown or Suspend rule at any percentage (e.g., 20%)."
            )
            self._hib_banner.pack(fill="x", pady=(6, 4), before=self._rules_list)
        else:
            self._hib_banner.pack_forget()

        if first_render:
            self._render_rules()
