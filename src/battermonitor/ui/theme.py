"""Theme palettes, dynamic font selection, and ttk styling."""

from __future__ import annotations

from dataclasses import dataclass
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk


@dataclass(frozen=True)
class ThemePalette:
    name: str
    bg: str
    sidebar: str
    surface: str
    surface_alt: str
    surface_hover: str
    border: str
    text: str
    text_muted: str
    text_subtle: str
    accent: str
    accent_hover: str
    accent_soft: str
    success: str
    success_soft: str
    warning: str
    warning_soft: str
    danger: str
    danger_soft: str
    info: str
    info_soft: str
    track: str


DARK_PALETTE = ThemePalette(
    name="dark",
    bg="#0B1120",
    sidebar="#0F172A",
    surface="#162032",
    surface_alt="#1C2940",
    surface_hover="#22324D",
    border="#26354D",
    text="#F1F5F9",
    text_muted="#94A3B8",
    text_subtle="#64748B",
    accent="#6366F1",
    accent_hover="#818CF8",
    accent_soft="#1E2552",
    success="#10B981",
    success_soft="#0D2F2A",
    warning="#F59E0B",
    warning_soft="#33250B",
    danger="#F43F5E",
    danger_soft="#381423",
    info="#38BDF8",
    info_soft="#0C2A3E",
    track="#223047",
)

LIGHT_PALETTE = ThemePalette(
    name="light",
    bg="#F3F6FB",
    sidebar="#FFFFFF",
    surface="#FFFFFF",
    surface_alt="#F8FAFC",
    surface_hover="#EEF2F8",
    border="#E2E8F0",
    text="#0F172A",
    text_muted="#475569",
    text_subtle="#94A3B8",
    accent="#4F46E5",
    accent_hover="#4338CA",
    accent_soft="#EEF2FF",
    success="#059669",
    success_soft="#ECFDF5",
    warning="#D97706",
    warning_soft="#FFFBEB",
    danger="#E11D48",
    danger_soft="#FFF1F2",
    info="#0284C7",
    info_soft="#F0F9FF",
    track="#E2E8F0",
)


def get_palette(name: str) -> ThemePalette:
    return LIGHT_PALETTE if name == "light" else DARK_PALETTE


def pick_fonts(root: tk.Misc) -> dict[str, str]:
    """Select the crispest installed UI and monospace font families per OS."""
    try:
        available = set(tkfont.families(root))
    except tk.TclError:
        available = set()

    ui_candidates = ("Segoe UI", "Inter", "Ubuntu", "Noto Sans", "Cantarell", "Liberation Sans", "DejaVu Sans")
    mono_candidates = ("Cascadia Mono", "JetBrains Mono", "Ubuntu Mono", "Consolas", "DejaVu Sans Mono")

    ui = next((f for f in ui_candidates if f in available), "TkDefaultFont")
    mono = next((f for f in mono_candidates if f in available), "TkFixedFont")
    return {"ui": ui, "mono": mono}


def apply_ttk_theme(root: tk.Tk, palette: ThemePalette, fonts: dict[str, str]) -> None:
    """Configure ttk styles so native widgets harmonize with custom canvas widgets."""
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    ui = fonts["ui"]
    root.configure(bg=palette.bg)

    style.configure(".", background=palette.bg, foreground=palette.text, font=(ui, 10))
    style.configure("TFrame", background=palette.bg)
    style.configure("Card.TFrame", background=palette.surface)
    style.configure("TLabel", background=palette.bg, foreground=palette.text, font=(ui, 10))
    style.configure("Card.TLabel", background=palette.surface, foreground=palette.text, font=(ui, 10))

    style.configure(
        "Vertical.TScrollbar",
        background=palette.surface_alt,
        troughcolor=palette.bg,
        bordercolor=palette.bg,
        arrowcolor=palette.text_muted,
        width=10,
        relief="flat",
    )
    style.map("Vertical.TScrollbar", background=[("active", palette.border)])

    style.configure(
        "Modern.TCombobox",
        fieldbackground=palette.surface_alt,
        background=palette.surface_alt,
        foreground=palette.text,
        bordercolor=palette.border,
        lightcolor=palette.border,
        darkcolor=palette.border,
        arrowcolor=palette.text_muted,
        padding=(8, 6),
    )
    style.map(
        "Modern.TCombobox",
        fieldbackground=[("readonly", palette.surface_alt)],
        foreground=[("readonly", palette.text)],
        selectbackground=[("readonly", palette.surface_alt)],
        selectforeground=[("readonly", palette.text)],
    )
    root.option_add("*TCombobox*Listbox.background", palette.surface)
    root.option_add("*TCombobox*Listbox.foreground", palette.text)
    root.option_add("*TCombobox*Listbox.selectBackground", palette.accent)
    root.option_add("*TCombobox*Listbox.selectForeground", "#FFFFFF")

    style.configure(
        "Modern.Horizontal.TScale",
        background=palette.surface,
        troughcolor=palette.track,
        bordercolor=palette.surface,
        sliderthickness=16,
    )
    style.configure(
        "Modern.TSpinbox",
        fieldbackground=palette.surface_alt,
        foreground=palette.text,
        background=palette.surface_alt,
        bordercolor=palette.border,
        arrowcolor=palette.text_muted,
        padding=(6, 5),
    )


def format_duration(minutes: float | None) -> str:
    if minutes is None or minutes <= 0:
        return "—"
    total_min = int(round(minutes))
    hours, mins = divmod(total_min, 60)
    if hours >= 24:
        days, rem_h = divmod(hours, 24)
        return f"{days}d {rem_h}h"
    if hours > 0:
        return f"{hours}h {mins:02d}m"
    return f"{mins}m"


def status_color(palette: ThemePalette, percentage: float | None, charging: bool) -> str:
    if charging:
        return palette.success
    if percentage is None:
        return palette.text_subtle
    if percentage <= 15:
        return palette.danger
    if percentage <= 30:
        return palette.warning
    if percentage >= 70:
        return palette.success
    return palette.info


def bind_mousewheel(canvas: tk.Canvas, widget: tk.Widget) -> None:
    """Cross-platform smooth vertical scroll binding for a Canvas container."""

    def _on_wheel(event: tk.Event) -> None:
        if getattr(event, "num", None) == 4:
            canvas.yview_scroll(-2, "units")
        elif getattr(event, "num", None) == 5:
            canvas.yview_scroll(2, "units")
        else:
            delta = getattr(event, "delta", 0)
            if delta:
                step = -1 if delta > 0 else 1
                canvas.yview_scroll(step * 2, "units")

    widget.bind("<Enter>", lambda _e: _bind_all(canvas, _on_wheel), add="+")
    widget.bind("<Leave>", lambda _e: _unbind_all(canvas), add="+")


def _bind_all(canvas: tk.Canvas, handler) -> None:
    canvas.bind_all("<MouseWheel>", handler)
    canvas.bind_all("<Button-4>", handler)
    canvas.bind_all("<Button-5>", handler)


def _unbind_all(canvas: tk.Canvas) -> None:
    canvas.unbind_all("<MouseWheel>")
    canvas.unbind_all("<Button-4>")
    canvas.unbind_all("<Button-5>")
