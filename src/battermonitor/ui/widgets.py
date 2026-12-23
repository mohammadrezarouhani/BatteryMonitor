"""Custom modern Tkinter Canvas widgets with dirty-checking for high performance."""

from __future__ import annotations

import tkinter as tk
from typing import Callable, Optional, Sequence

from battermonitor.ui.theme import ThemePalette


class ModernCard(tk.Frame):
    """Flat elevated container with subtle 1px border and consistent padding."""

    def __init__(
        self,
        parent: tk.Misc,
        palette: ThemePalette,
        padding: tuple[int, int] = (18, 16),
        alt: bool = False,
        **kwargs,
    ) -> None:
        bg = palette.surface_alt if alt else palette.surface
        super().__init__(
            parent,
            bg=bg,
            highlightbackground=palette.border,
            highlightthickness=1,
            bd=0,
            **kwargs,
        )
        self._bg = bg
        self._palette = palette
        self._alt = alt
        self.body = tk.Frame(self, bg=bg, bd=0)
        self.body.pack(fill="both", expand=True, padx=padding[0], pady=padding[1])

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        bg = palette.surface_alt if self._alt else palette.surface
        self._bg = bg
        self.configure(bg=bg, highlightbackground=palette.border)
        self.body.configure(bg=bg)


class PillBadge(tk.Label):
    """Compact rounded-style status indicator label."""

    def __init__(
        self,
        parent: tk.Misc,
        text: str,
        fg: str,
        bg: str,
        font_family: str,
        size: int = 9,
    ) -> None:
        super().__init__(
            parent,
            text=text,
            fg=fg,
            bg=bg,
            font=(font_family, size, "bold"),
            padx=10,
            pady=3,
            bd=0,
        )

    def update_badge(self, text: str, fg: str, bg: str) -> None:
        if self.cget("text") != text or self.cget("fg") != fg or self.cget("bg") != bg:
            self.configure(text=text, fg=fg, bg=bg)


class ModernButton(tk.Button):
    """Flat modern button with subtle hover feedback."""

    def __init__(
        self,
        parent: tk.Misc,
        text: str,
        command: Callable[[], None],
        palette: ThemePalette,
        font_family: str,
        variant: str = "secondary",  # "primary" | "secondary" | "danger" | "ghost"
        padx: int = 14,
        pady: int = 7,
        font_size: int = 9,
    ) -> None:
        self._variant = variant
        self._palette = palette
        bg, hover, fg, border = self._colors(palette, variant)
        super().__init__(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=hover,
            activeforeground=fg,
            disabledforeground=palette.text_subtle,
            relief="flat",
            bd=0,
            highlightthickness=1 if border else 0,
            highlightbackground=border or bg,
            cursor="hand2",
            font=(font_family, font_size, "bold" if variant in {"primary", "danger"} else "normal"),
            padx=padx,
            pady=pady,
        )
        self._base_bg = bg
        self._hover_bg = hover
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)

    @staticmethod
    def _colors(palette: ThemePalette, variant: str) -> tuple[str, str, str, Optional[str]]:
        if variant == "primary":
            return palette.accent, palette.accent_hover, "#FFFFFF", None
        if variant == "danger":
            return palette.danger, "#FB7185", "#FFFFFF", None
        if variant == "ghost":
            return palette.surface, palette.surface_hover, palette.text_muted, None
        return palette.surface_alt, palette.surface_hover, palette.text, palette.border

    def _on_enter(self, _event: tk.Event) -> None:
        if str(self.cget("state")) != "disabled":
            self.configure(bg=self._hover_bg)

    def _on_leave(self, _event: tk.Event) -> None:
        if str(self.cget("state")) != "disabled":
            self.configure(bg=self._base_bg)

    def apply_theme(self, palette: ThemePalette, variant: Optional[str] = None) -> None:
        if variant is not None:
            self._variant = variant
        self._palette = palette
        bg, hover, fg, border = self._colors(palette, self._variant)
        self._base_bg = bg
        self._hover_bg = hover
        self.configure(
            bg=bg,
            fg=fg,
            activebackground=hover,
            activeforeground=fg,
            disabledforeground=palette.text_subtle,
            highlightthickness=1 if border else 0,
            highlightbackground=border or bg,
        )


class ToggleSwitch(tk.Canvas):
    """Modern pill-shaped on/off toggle switch drawn on Canvas."""

    def __init__(
        self,
        parent: tk.Misc,
        palette: ThemePalette,
        initial: bool = False,
        on_toggle: Callable[[bool], None] | None = None,
        width: int = 44,
        height: int = 24,
        bg_override: Optional[str] = None,
    ) -> None:
        self._bg = bg_override or palette.surface
        super().__init__(
            parent,
            width=width,
            height=height,
            bg=self._bg,
            bd=0,
            highlightthickness=0,
            cursor="hand2",
        )
        self._palette = palette
        self._sw_w = width
        self._sw_h = height
        self._value = bool(initial)
        self._on_toggle = on_toggle
        self._enabled = True
        self.bind("<Button-1>", self._handle_click)
        self._draw()

    def get(self) -> bool:
        return self._value

    def set(self, value: bool, notify: bool = False) -> None:
        new_val = bool(value)
        if new_val != self._value:
            self._value = new_val
            self._draw()
            if notify and self._on_toggle:
                self._on_toggle(self._value)

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)
        self.configure(cursor="hand2" if self._enabled else "arrow")
        self._draw()

    def apply_theme(self, palette: ThemePalette, bg_override: Optional[str] = None) -> None:
        self._palette = palette
        self._bg = bg_override or palette.surface
        self.configure(bg=self._bg)
        self._draw()

    def _handle_click(self, _event: tk.Event) -> None:
        if not self._enabled:
            return
        self._value = not self._value
        self._draw()
        if self._on_toggle:
            self._on_toggle(self._value)

    def _draw(self) -> None:
        self.delete("all")
        w, h = self._sw_w, self._sw_h
        r = h // 2
        if not self._enabled:
            track = self._palette.track
            knob = self._palette.text_subtle
        elif self._value:
            track = self._palette.accent
            knob = "#FFFFFF"
        else:
            track = self._palette.track
            knob = "#E2E8F0" if self._palette.name == "dark" else "#FFFFFF"

        self.create_oval(1, 1, h - 1, h - 1, fill=track, outline="")
        self.create_oval(w - h + 1, 1, w - 1, h - 1, fill=track, outline="")
        self.create_rectangle(r, 1, w - r, h - 1, fill=track, outline="")

        pad = 3
        d = h - pad * 2
        x0 = (w - d - pad) if self._value else pad
        self.create_oval(x0, pad, x0 + d, pad + d, fill=knob, outline="")


class CircularGauge(tk.Canvas):
    """Crisp circular battery gauge with dirty-check signature to avoid redundant redraws."""

    def __init__(
        self,
        parent: tk.Misc,
        palette: ThemePalette,
        font_family: str,
        size: int = 196,
    ) -> None:
        super().__init__(
            parent,
            width=size,
            height=size,
            bg=palette.surface,
            bd=0,
            highlightthickness=0,
        )
        self._palette = palette
        self._font = font_family
        self._size = size
        self._last_sig: Optional[tuple] = None
        self._state: tuple[Optional[float], str, str, str] = (None, "—", "Checking", palette.text_subtle)
        self._draw()

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.configure(bg=palette.surface)
        self._last_sig = None
        self._draw()

    def set_value(self, percent: Optional[float], subtitle: str, accent_color: str, center_text: Optional[str] = None) -> None:
        pct_rounded = round(percent, 1) if percent is not None else None
        display = center_text if center_text is not None else (f"{percent:.0f}%" if percent is not None else "—")
        sig = (pct_rounded, display, subtitle, accent_color, self._palette.name)
        if sig == self._last_sig:
            return
        self._last_sig = sig
        self._state = (percent, display, subtitle, accent_color)
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        s = self._size
        pad = 16
        width = 14
        percent, display, subtitle, color = self._state

        # Background track arc
        self.create_arc(
            pad, pad, s - pad, s - pad,
            start=0, extent=359.9,
            style="arc", outline=self._palette.track, width=width,
        )

        # Progress arc starting from 12 o'clock clockwise
        if percent is not None and percent > 0:
            extent = -max(1.0, min(359.9, (percent / 100.0) * 359.9))
            self.create_arc(
                pad, pad, s - pad, s - pad,
                start=90, extent=extent,
                style="arc", outline=color, width=width,
            )

        # Subtle inner ring
        inner_pad = pad + 18
        self.create_oval(
            inner_pad, inner_pad, s - inner_pad, s - inner_pad,
            outline=self._palette.border, width=1,
        )

        cx = cy = s / 2
        self.create_text(
            cx, cy - 8,
            text=display,
            fill=self._palette.text,
            font=(self._font, 32, "bold"),
        )
        self.create_text(
            cx, cy + 24,
            text=subtitle,
            fill=color if subtitle else self._palette.text_muted,
            font=(self._font, 10, "bold"),
        )


class HorizontalBar(tk.Canvas):
    """Sleek pill-shaped horizontal progress / capacity comparison bar."""

    def __init__(
        self,
        parent: tk.Misc,
        palette: ThemePalette,
        height: int = 10,
        bg_override: Optional[str] = None,
    ) -> None:
        self._bg = bg_override or palette.surface
        super().__init__(
            parent,
            height=height,
            bg=self._bg,
            bd=0,
            highlightthickness=0,
        )
        self._palette = palette
        self._height = height
        self._ratio = 0.0
        self._color = palette.success
        self.bind("<Configure>", lambda _e: self._draw())

    def set_value(self, ratio: float, color: str) -> None:
        clamped = max(0.0, min(1.0, float(ratio)))
        if abs(clamped - self._ratio) < 0.002 and color == self._color:
            return
        self._ratio = clamped
        self._color = color
        self._draw()

    def apply_theme(self, palette: ThemePalette, bg_override: Optional[str] = None) -> None:
        self._palette = palette
        self._bg = bg_override or palette.surface
        self.configure(bg=self._bg)
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        w = max(20, self.winfo_width())
        h = self._height
        r = h // 2
        track = self._palette.track
        self.create_oval(0, 0, h, h, fill=track, outline="")
        self.create_oval(w - h, 0, w, h, fill=track, outline="")
        self.create_rectangle(r, 0, w - r, h, fill=track, outline="")

        fill_w = int(w * self._ratio)
        if fill_w > 0:
            fill_w = max(h, fill_w)
            self.create_oval(0, 0, h, h, fill=self._color, outline="")
            self.create_oval(fill_w - h, 0, fill_w, h, fill=self._color, outline="")
            if fill_w > h:
                self.create_rectangle(r, 0, fill_w - r, h, fill=self._color, outline="")


class SparklineChart(tk.Canvas):
    """Lightweight live area/line chart with gridlines and dirty-checking."""

    def __init__(
        self,
        parent: tk.Misc,
        palette: ThemePalette,
        font_family: str,
        height: int = 165,
    ) -> None:
        super().__init__(
            parent,
            height=height,
            bg=palette.surface,
            bd=0,
            highlightthickness=0,
        )
        self._palette = palette
        self._font = font_family
        self._values: list[float] = []
        self._unit = "%"
        self._color = palette.accent
        self._fixed_range: Optional[tuple[float, float]] = (0.0, 100.0)
        self._last_sig: Optional[tuple] = None
        self.bind("<Configure>", lambda _e: self._draw(force=True))

    def apply_theme(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.configure(bg=palette.surface)
        self._draw(force=True)

    def set_series(
        self,
        values: Sequence[float],
        unit: str,
        color: str,
        fixed_range: Optional[tuple[float, float]] = None,
    ) -> None:
        rounded = tuple(round(v, 2) for v in values)
        sig = (rounded, unit, color, fixed_range, self._palette.name)
        if sig == self._last_sig:
            return
        self._last_sig = sig
        self._values = list(values)
        self._unit = unit
        self._color = color
        self._fixed_range = fixed_range
        self._draw(force=True)

    def _draw(self, force: bool = False) -> None:
        if not force:
            return
        self.delete("all")
        w = max(120, self.winfo_width())
        h = max(80, self.winfo_height())
        pad_l, pad_r, pad_t, pad_b = 44, 14, 16, 22
        plot_w = max(10, w - pad_l - pad_r)
        plot_h = max(10, h - pad_t - pad_b)

        vals = self._values
        if self._fixed_range is not None:
            y_min, y_max = self._fixed_range
        elif vals:
            lo, hi = min(vals), max(vals)
            span = max(2.0, hi - lo)
            y_min = max(0.0, lo - span * 0.15)
            y_max = hi + span * 0.15
        else:
            y_min, y_max = 0.0, 100.0

        if y_max <= y_min:
            y_max = y_min + 1.0

        # Horizontal gridlines
        for step in (0.0, 0.25, 0.5, 0.75, 1.0):
            y = pad_t + plot_h * (1.0 - step)
            label_val = y_min + (y_max - y_min) * step
            self.create_line(pad_l, y, w - pad_r, y, fill=self._palette.border, dash=(3, 4))
            lbl = f"{label_val:.0f}{self._unit}" if self._unit == "%" else f"{label_val:.1f}"
            self.create_text(
                pad_l - 8, y,
                text=lbl,
                anchor="e",
                fill=self._palette.text_subtle,
                font=(self._font, 8),
            )

        if not vals:
            self.create_text(
                pad_l + plot_w / 2, pad_t + plot_h / 2,
                text="Collecting telemetry samples…",
                fill=self._palette.text_subtle,
                font=(self._font, 9),
            )
            return

        if len(vals) == 1:
            vals = [vals[0], vals[0]]

        n = len(vals)
        points: list[tuple[float, float]] = []
        for idx, v in enumerate(vals):
            x = pad_l + (idx / (n - 1)) * plot_w
            norm = max(0.0, min(1.0, (v - y_min) / (y_max - y_min)))
            y = pad_t + plot_h * (1.0 - norm)
            points.append((x, y))

        # Subtle filled band under curve (stippled for clean translucency in Tkinter)
        poly_coords: list[float] = []
        for x, y in points:
            poly_coords.extend((x, y))
        poly_coords.extend((points[-1][0], pad_t + plot_h, points[0][0], pad_t + plot_h))
        self.create_polygon(poly_coords, fill=self._color, outline="", stipple="gray12")

        # Main trend line
        line_coords: list[float] = []
        for x, y in points:
            line_coords.extend((x, y))
        self.create_line(line_coords, fill=self._color, width=2.5, smooth=False)

        # Latest point marker
        lx, ly = points[-1]
        self.create_oval(lx - 5, ly - 5, lx + 5, ly + 5, fill=self._color, outline=self._palette.surface, width=2)

        # Axis caption
        self.create_text(
            pad_l, h - 8,
            text=f"Oldest ({len(self._values)} samples)",
            anchor="w",
            fill=self._palette.text_subtle,
            font=(self._font, 8),
        )
        self.create_text(
            w - pad_r, h - 8,
            text=f"Now: {self._values[-1]:.1f}{self._unit}",
            anchor="e",
            fill=self._palette.text_muted,
            font=(self._font, 8, "bold"),
        )
