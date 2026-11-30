"""Figure canvas and axes in millimetres, panel letters and which artists belong to each panel."""

from __future__ import annotations

from collections.abc import Sequence

import matplotlib.pyplot as plt
from matplotlib.artist import Artist
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.text import Annotation, Text
from matplotlib.transforms import Bbox

from .style import SIZES

MM = 1 / 25.4  # inches per mm


def new_figure(width: float, height: float) -> Figure:
    """Figure of exact size in mm."""
    return plt.figure(figsize=(width * MM, height * MM))


def _size_mm(fig: Figure) -> tuple[float, float]:
    w, h = fig.get_size_inches()
    return w / MM, h / MM


def add_axes_mm(fig: Figure, left: float, top: float, width: float, height: float, **kwargs) -> Axes:
    """Axes box (spines, not tick labels) at an exact position in mm from the figure's top-left corner."""
    fw, fh = _size_mm(fig)
    return fig.add_axes((left / fw, 1 - (top + height) / fh, width / fw, height / fh), **kwargs)


def panel_letter(
    fig: Figure,
    letter: str,
    left: float,
    top: float,
    title: str | None = None,
    over: Axes | Sequence[Axes] | None = None,
) -> Text:
    """Bold 8 pt panel letter with its top-left corner at ``left, top`` (mm).

    An optional panel title sits on its line, centered over the axes ``over`` (the plot or plots it titles).
    """
    fw, fh = _size_mm(fig)
    t = fig.text(left / fw, 1 - top / fh, letter, fontsize=SIZES["panel"], fontweight="bold", ha="left", va="top")
    t._scifig_panel = (letter, "letter")  # the SVG groups each panel's artists (export.save)
    if title:
        if over is None:
            raise ValueError("A panel title is centered over its plot: pass the axes it titles as `over`.")
        axes = [over] if isinstance(over, Axes) else list(over)

        def span(renderer):  # at draw time, since equal aspect resizes axes
            return Bbox.union([a.get_window_extent(renderer) for a in axes])

        annotation = Annotation(
            title, xy=(0.5, 0), xycoords=(span, t), ha="center", va="bottom", fontsize=SIZES["text"]
        )
        annotation._scifig_panel = (letter, "title")
        fig.add_artist(annotation)
    return t


def ylabel(ax: Axes, text: str, left: float) -> None:
    """Y label whose left edge sits at ``left`` mm from the figure's left edge, flush with the panel letter.

    ``style.md``, Panels: the letter's column holds only vertical text, lined up with the letter.
    """
    p, fw = ax.get_position(), _size_mm(ax.figure)[0]
    ax.set_ylabel(text, va="top")  # rotated: "top" is the label's left edge
    ax.yaxis.set_label_coords((left / fw - p.x0) / p.width, 0.5)


def panels(fig: Figure) -> dict[Artist, tuple[str, str]]:
    """The panel letter and role of each figure-level artist that belongs to one panel.

    The one definition of panel membership (``style.md``, Panels: nothing of a panel lies left of or above its
    letter).

    ``panel_letter`` tags letters and titles. Any other artist belongs to the panel of its top-left corner (an
    axes by its plot box, not its tick labels): the closest row of letters above it, and in that row the rightmost
    letter left of it. One whose bottom-right corner falls in another panel, or in none, spans panels and belongs
    to none.
    """
    renderer = fig.canvas.get_renderer()
    tagged = {a: a._scifig_panel for a in fig.get_children() if getattr(a, "_scifig_panel", None)}
    letters = {}
    for artist, (letter, role) in tagged.items():
        if role == "letter":
            box = artist.get_window_extent(renderer)
            letters[letter] = (box.x0, box.y1)

    row = fig.dpi * MM  # letters of a row line up (style.md); 1 mm apart at most

    def owner(x: float, y: float) -> str | None:
        """The panel of point (x, y): the closest row of letters above it, the rightmost letter left of it there."""
        above = [(ly, lx, letter) for letter, (lx, ly) in letters.items() if lx <= x + 1 and ly >= y - 1]
        if not above:
            return None
        lowest = min(ly for ly, _, _ in above)
        return max((lx, letter) for ly, lx, letter in above if ly - lowest <= row)[1]

    out = dict(tagged)
    for artist in fig.get_children():
        if artist is fig.patch or artist in out:
            continue
        try:
            box = artist.bbox if isinstance(artist, Axes) else artist.get_window_extent(renderer)
        except (AttributeError, NotImplementedError, RuntimeError):
            continue
        letter = owner(box.x0, box.y1)
        if letter is not None and letter == owner(box.x1, box.y0):
            out[artist] = (letter, "axes" if isinstance(artist, Axes) else type(artist).__name__.lower())
    return out
