"""Cancellable safety countdown dialog before destructive power actions."""

from __future__ import annotations

import tkinter as tk
from typing import Callable

from battermonitor.domain.models import BatteryRule
from battermonitor.ui.theme import ThemePalette
from battermonitor.ui.widgets import HorizontalBar, ModernButton


class CountdownDialog(tk.Toplevel):
    """Non-blocking modal dialog giving the user time to cancel shutdown/hibernate."""

    def __init__(
        self,
        parent: tk.Misc,
        palette: ThemePalette,
        font_family: str,
        rule: BatteryRule,
        seconds: int,
        on_confirm: Callable[[], None],
        on_cancel: Callable[[], None],
    ) -> None:
        super().__init__(parent)
        self._palette = palette
        self._total = max(5, int(seconds))
        self._remaining = self._total
        self._on_confirm = on_confirm
        self._on_cancel = on_cancel
        self._finished = False
        self._after_id: str | None = None

        self.title(f"BatterMonitor — {rule.action.label}")
        self.configure(bg=palette.surface)
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        self.attributes("-topmost", True)
        self.protocol("WM_DELETE_WINDOW", self._cancel)

        wrap = tk.Frame(self, bg=palette.surface, padx=26, pady=22)
        wrap.pack(fill="both", expand=True)

        tk.Label(
            wrap,
            text=f"⚠  {rule.action.label} Scheduled",
            bg=palette.surface,
            fg=palette.danger,
            font=(font_family, 14, "bold"),
        ).pack(anchor="w")

        tk.Label(
            wrap,
            text=f"Rule '{rule.name}' triggered ({rule.describe()}).\nSave your work or cancel to abort.",
            bg=palette.surface,
            fg=palette.text_muted,
            font=(font_family, 10),
            justify="left",
        ).pack(anchor="w", pady=(8, 16))

        self._count_label = tk.Label(
            wrap,
            text=f"Executing in {self._remaining}s…",
            bg=palette.surface,
            fg=palette.text,
            font=(font_family, 18, "bold"),
        )
        self._count_label.pack(anchor="w")

        self._bar = HorizontalBar(wrap, palette, height=10, bg_override=palette.surface)
        self._bar.pack(fill="x", pady=(10, 20))
        self._bar.set_value(1.0, palette.danger)

        btns = tk.Frame(wrap, bg=palette.surface)
        btns.pack(fill="x")
        ModernButton(
            btns,
            text="Cancel Action",
            command=self._cancel,
            palette=palette,
            font_family=font_family,
            variant="primary",
        ).pack(side="right")
        ModernButton(
            btns,
            text="Run Now",
            command=self._confirm,
            palette=palette,
            font_family=font_family,
            variant="danger",
        ).pack(side="right", padx=(0, 10))

        self._center(parent)
        self.grab_set()
        self._tick()

    def _center(self, parent: tk.Misc) -> None:
        self.update_idletasks()
        pw = parent.winfo_width()
        ph = parent.winfo_height()
        px = parent.winfo_rootx()
        py = parent.winfo_rooty()
        w = max(420, self.winfo_reqwidth())
        h = self.winfo_reqheight()
        x = px + max(0, (pw - w) // 2)
        y = py + max(0, (ph - h) // 2)
        self.geometry(f"{w}x{h}+{x}+{y}")

    def _tick(self) -> None:
        if self._finished:
            return
        if self._remaining <= 0:
            self._confirm()
            return
        self._count_label.configure(text=f"Executing in {self._remaining}s…")
        self._bar.set_value(self._remaining / self._total, self._palette.danger)
        self._remaining -= 1
        self._after_id = self.after(1000, self._tick)

    def _confirm(self) -> None:
        if self._finished:
            return
        self._finished = True
        if self._after_id is not None:
            self.after_cancel(self._after_id)
        self.destroy()
        self._on_confirm()

    def _cancel(self) -> None:
        if self._finished:
            return
        self._finished = True
        if self._after_id is not None:
            self.after_cancel(self._after_id)
        self.destroy()
        self._on_cancel()
