"""scifig: style, mm layout, recurring elements and export for Nature-style research figures."""

from importlib.metadata import version

from .benchmark import benchmark_table
from .elements import (
    BadgeHandle,
    badge,
    badge_handle,
    colorbar,
    embedding_axes,
    ink_on,
    key,
    place_badges,
    row_badges,
    scale_bar,
)
from .export import save
from .layout import MM, add_axes_mm, new_figure, panel_letter, panels, ylabel
from .plots import dotplot
from .style import LINEWIDTHS, SIZES, apply_style

__all__ = [
    "BadgeHandle",
    "LINEWIDTHS",
    "MM",
    "SIZES",
    "add_axes_mm",
    "apply_style",
    "badge",
    "badge_handle",
    "benchmark_table",
    "colorbar",
    "dotplot",
    "embedding_axes",
    "ink_on",
    "key",
    "new_figure",
    "panel_letter",
    "panels",
    "place_badges",
    "row_badges",
    "save",
    "scale_bar",
    "ylabel",
]
__version__ = version("sci-figures")
