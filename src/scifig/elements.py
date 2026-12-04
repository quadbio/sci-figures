"""Recurring visual elements: embedding axis arrows, end-labelled colorbars, scale bars, badges and badge keys."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np
from matplotlib.axes import Axes
from matplotlib.colorbar import Colorbar
from matplotlib.colors import to_rgb
from matplotlib.font_manager import FontProperties
from matplotlib.legend import Legend
from matplotlib.legend_handler import HandlerBase
from matplotlib.lines import Line2D
from matplotlib.markers import MarkerStyle
from matplotlib.text import Text
from matplotlib.textpath import TextPath
from matplotlib.transforms import Affine2D, offset_copy

from .layout import MM, _size_mm
from .style import LINEWIDTHS, SIZES


def embedding_axes(ax: Axes, basis: str = "UMAP", arrow_mm: float = 5.0) -> None:
    """Replace frame and ticks with an L-shaped indicator labelled ``basis``1/2 at the bottom-left.

    Fits the view to the data so the indicator sits at the scatter's corner. Call after plotting.
    """
    ax.margins(0.02)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_xlabel("")
    ax.set_ylabel("")
    for s in ax.spines.values():
        s.set_visible(False)
    fw, fh = _size_mm(ax.figure)
    w_mm, h_mm = ax.get_position().width * fw, ax.get_position().height * fh
    arrow = {
        "arrowstyle": "-|>,head_length=0.25,head_width=0.12",
        "lw": LINEWIDTHS["axis"],
        "color": "black",
        "shrinkA": 0,
        "shrinkB": 0,
    }
    kw = {"xycoords": "axes fraction", "textcoords": "axes fraction", "arrowprops": arrow, "annotation_clip": False}
    ax.annotate("", xy=(arrow_mm / w_mm, 0), xytext=(0, 0), **kw)
    ax.annotate("", xy=(0, arrow_mm / h_mm), xytext=(0, 0), **kw)
    t = {"fontsize": SIZES["text"], "transform": ax.transAxes, "clip_on": False}
    ax.text(0, -0.8 / h_mm, f"{basis}1", ha="left", va="top", **t)
    ax.text(-0.8 / w_mm, 0, f"{basis}2", ha="right", va="bottom", rotation=90, **t)


def colorbar(
    mappable,
    cax: Axes,
    label: str | None = None,
    ends: tuple[str, str] | None = ("Low", "High"),
    orientation: str = "vertical",
) -> Colorbar:
    """Thin colorbar in ``cax`` (e.g. 1.5 x 12 mm), ticked at its ends only.

    ``ends`` replaces the end labels; ``None`` keeps the numbers (set vmin/vmax so they are
    exact). ``label`` sits above the bar, flush with its left edge. Horizontal end labels align
    inwards, so nothing overhangs the bar.
    """
    cb = cax.figure.colorbar(mappable, cax=cax, orientation=orientation)
    cb.outline.set_visible(False)
    cb.set_ticks([mappable.norm.vmin, mappable.norm.vmax])
    if ends is not None:
        cb.set_ticklabels(list(ends))
    cb.ax.tick_params(length=0, pad=1, labelsize=SIZES["text"])
    if orientation == "horizontal":
        lo, hi = cb.ax.get_xticklabels()
        lo.set_horizontalalignment("left")
        hi.set_horizontalalignment("right")
    if label:
        cax.set_title(label, loc="left", fontsize=SIZES["text"], pad=SIZES["text"] * 0.6 + 2)
    return cb


def scale_bar(
    ax: Axes, length: float, unit: str = "µm", data_unit_size: float = 1.0, loc: str = "lower right", **kwargs
):
    """Scale bar of ``length`` ``unit``, drawn in ``ax``'s data coordinates so it survives layout changes.

    ``data_unit_size`` is the size of one data unit in ``unit`` (e.g. µm per pixel). Other
    keyword arguments go to ``AnchoredSizeBar`` (e.g. ``bbox_to_anchor`` to place it outside
    the image). ``save`` reports its length on the page.
    """
    from mpl_toolkits.axes_grid1.anchored_artists import AnchoredSizeBar

    kw = {"pad": 0.5, "sep": 2.0, "frameon": False, "size_vertical": 0, "fontproperties": {"size": SIZES["text"]}}
    kw |= kwargs
    bar = AnchoredSizeBar(ax.transData, length / data_unit_size, f"{length:g} {unit}", loc, **kw)
    bar.size_bar.get_children()[0].set_linewidth(LINEWIDTHS["data"])
    bar._scifig = {"length": length, "unit": unit, "data_length": length / data_unit_size}
    ax.add_artist(bar)
    return bar


def ink_on(color) -> str:
    """Black or white, whichever reads on ``color``: black above WCAG relative luminance 0.179."""
    r, g, b = (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in to_rgb(color))
    return "black" if 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.179 else "white"


def _filled(marker: str) -> MarkerStyle:
    style = MarkerStyle(marker)
    if not style.is_filled():
        raise ValueError(f"A badge is a filled shape; {marker!r} is a line marker.")
    return style


def badge(
    ax: Axes,
    x: float,
    y: float,
    color,
    id: str | int | None = None,
    diameter: float = 3.0,
    transform=None,
    marker: str = "o",
    fontsize: float | None = None,
    edgecolor=None,
):
    """An entity's mark: a filled shape (``diameter`` mm) with an optional centred ID.

    The ID is ``fontsize`` pt (default ``SIZES["min"]``), black or white by contrast (`ink_on`).
    ``edgecolor`` outlines the shape, e.g. over points of its own color. ``transform`` defaults to
    data coordinates; axes or blended transforms (``ax.get_yaxis_transform()``) place a badge
    beside the data. Returns ``(marker, text)``.

    ``marker`` is a filled matplotlib marker, so different kinds of entity can carry different
    shapes. At one ``diameter``, a diamond (``"D"``) leaves the ID as much room as a circle
    (equal inscribed square) but its tips reach 1.41x further; space neighbouring badges for that.
    """
    _filled(marker)
    transform = transform or ax.transData
    (marker,) = ax.plot(
        [x],
        [y],
        marker=marker,
        ls="",
        markersize=diameter * MM * 72,
        markerfacecolor=color,
        markeredgecolor="none" if edgecolor is None else edgecolor,
        markeredgewidth=LINEWIDTHS["axis"],
        transform=transform,
        clip_on=False,
        scalex=False,
        scaley=False,
    )
    text = None
    if id is not None:
        text = ax.text(
            x,
            y,
            str(id),
            transform=transform,
            ha="center",
            va="center_baseline",
            fontsize=SIZES["min"] if fontsize is None else fontsize,
            color=ink_on(color),
            clip_on=False,
        )
    return marker, text


def _path(marker: str):
    style = MarkerStyle(marker)
    return style.get_path().transformed(style.get_transform())


def _width(marker: str) -> float:
    """Width of a marker's shape relative to a circle's at one markersize: a diamond's tips reach 1.41x further."""
    return _path(marker).get_extents().width / _path("o").get_extents().width


def _reach(marker: str) -> float:
    """Radius of the circle enclosing a marker's shape relative to a circle's: 1.41 for a square's corners."""
    if marker == "o":  # its Bezier control points lie outside it
        return 1.0
    return np.hypot(*_path(marker).vertices.T).max() / (_path("o").get_extents().width / 2)


def place_badges(
    ax: Axes,
    xy,
    labels,
    marks: Mapping[str, tuple],
    *,
    marker: str = "o",
    diameter: float = 3.0,
    edgecolor="white",
    keep_clear: Sequence[Axes] = (),
    min_points: int = 1,
    bins: int = 60,
) -> dict[str, tuple]:
    """A `badge` for each label at its densest spot among the points ``xy`` (n x 2), clear of the other badges.

    ``marks`` maps a label to its ``(color, id)``; labels without a mark or with fewer than ``min_points`` points
    get none. Larger labels are placed first. A badge that would overlap one already placed, or an axes in
    ``keep_clear`` (e.g. an inset), moves to the label's next densest spot on a ``bins`` x ``bins`` grid, or, if
    none is free, to the free spot nearest its densest one. ``edgecolor`` outlines each badge against its own points.

    Badges are spaced in mm on the page: set the axes' position, limits and aspect first. Returns `badge`'s
    ``(marker, text)`` per label.

    Raises
    ------
    ValueError
        If the points span too few mm on the page for all badges.
    """
    xy = np.asarray(xy, dtype=float)
    values = np.asarray(labels).astype(str)
    marks = {str(k): v for k, v in marks.items()}
    names, counts = np.unique(values, return_counts=True)
    order = [names[i] for i in np.argsort(-counts, kind="stable") if names[i] in marks and counts[i] >= min_points]
    ax.autoscale_view()
    ax.apply_aspect()  # an equal aspect shrinks the axes box: measure the box it will be drawn in
    to_mm = ax.figure.dpi_scale_trans.inverted() + Affine2D().scale(25.4)
    gap = 1.1 * diameter * _reach(marker)  # between badge centres, whatever their angle, with a margin
    boxes = [to_mm.transform(ax.figure.transFigure.transform(o.get_position().get_points())) for o in keep_clear]
    placed: list[np.ndarray] = []

    def free(x: float, y: float) -> bool:
        p = to_mm.transform(ax.transData.transform((x, y)))
        if any(((lo - gap / 2 <= p) & (p <= hi + gap / 2)).all() for lo, hi in boxes):
            return False
        return all(np.hypot(*(p - q)) >= gap for q in placed)

    lo, hi = xy.min(axis=0), xy.max(axis=0)
    edges = [np.linspace(lo[d], hi[d], bins + 1) for d in (0, 1)]
    centres = np.stack(np.meshgrid(*[(e[:-1] + e[1:]) / 2 for e in edges], indexing="ij"), axis=-1)
    drawn = {}
    for label in order:
        pts = xy[values == label]
        h, _, _ = np.histogram2d(pts[:, 0], pts[:, 1], bins=edges)
        dense = [np.unravel_index(f, h.shape) for f in np.argsort(h, axis=None, kind="stable")[::-1] if h.flat[f] > 0]
        spot = next((ij for ij in dense if free(*centres[ij])), None)
        if spot is None:  # every spot of the label taken: the free spot nearest its densest one
            dist = np.hypot(*(centres - centres[dense[0]]).transpose(2, 0, 1))
            near = (np.unravel_index(f, dist.shape) for f in np.argsort(dist, axis=None, kind="stable"))
            spot = next((ij for ij in near if free(*centres[ij])), None)
            if spot is None:
                raise ValueError(f"No room for the badge of {label!r}: the points span too few mm for all badges.")
        x, y = centres[spot]
        placed.append(to_mm.transform(ax.transData.transform((x, y))))
        color, id_ = marks[label]
        drawn[label] = badge(ax, x, y, color, id=id_, marker=marker, diameter=diameter, edgecolor=edgecolor)
    return drawn


def row_badges(
    ax: Axes, rows: Sequence[tuple], *, marker: str = "o", diameter: float = 3.0, gap: float = 0.5, edgecolor=None
) -> list[tuple]:
    """Badges as row labels: the ``(color, id)`` of row ``i`` left of the y-axis at y = ``i``, instead of tick labels.

    ``gap`` mm lies between a badge and the axis, whatever the axes' width. Rows sit at y = 0, 1, ..., as `dotplot`
    and ``ax.barh(range(n), ...)`` place them. Returns `badge`'s ``(marker, text)`` per row.
    """
    ax.set_yticks([])
    beside = offset_copy(
        ax.get_yaxis_transform(), ax.figure, x=-(diameter / 2 * _width(marker) + gap) * MM, units="inches"
    )
    return [
        badge(ax, 0, i, color, id=id_, marker=marker, diameter=diameter, transform=beside, edgecolor=edgecolor)
        for i, (color, id_) in enumerate(rows)
    ]


class BadgeHandle:
    """A legend entry drawn as a badge; make one with `badge_handle`."""

    def __init__(self, color, id=None, marker="o", edgecolor=None, label=""):
        _filled(marker)
        self.color, self.id, self.marker, self.edgecolor, self.label = color, id, marker, edgecolor, label

    def get_label(self) -> str:
        """The legend's text for this entry."""
        return self.label


def badge_handle(color, id: str | int | None = None, *, marker: str = "o", label: str = "", edgecolor=None):
    """Legend handle for `badge`'s mark: ``ax.legend(handles=[sf.badge_handle(color, id="5", label="Forebrain")])``.

    The badge fills the legend's handle box (``handleheight`` and ``handlelength``; matplotlib
    takes a descent off the height). The ID takes the legend's font size, shrunk only where two
    digits would not fit the badge; at ``handleheight=2`` and above they fit.
    """
    return BadgeHandle(color, id, marker, edgecolor, label)


class _HandlerBadge(HandlerBase):
    def create_artists(self, legend, orig_handle, xdescent, ydescent, width, height, fontsize, trans):
        h = orig_handle
        style = _filled(h.marker)
        extent = style.get_path().transformed(style.get_transform()).get_extents()
        edge = 0 if h.edgecolor is None else LINEWIDTHS["axis"]
        size = (min(width, height) - edge) / max(extent.width, extent.height)  # markersize, pt
        centre = (width / 2 - xdescent, height / 2 - ydescent)
        mark = Line2D(
            [centre[0]],
            [centre[1]],
            marker=h.marker,
            ls="",
            markersize=size,
            markerfacecolor=h.color,
            markeredgecolor="none" if h.edgecolor is None else h.edgecolor,
            markeredgewidth=LINEWIDTHS["axis"],
            transform=trans,
        )
        if h.id is None:
            return [mark]
        # The ID's room is the square inscribed in a circle of the markersize, as in `badge`.
        ink = TextPath((0, 0), "00", prop=FontProperties(size=fontsize)).get_extents()
        idsize = min(fontsize, fontsize * size / 2**0.5 / max(ink.width, ink.height))
        text = Text(*centre, str(h.id), ha="center", va="center_baseline", fontsize=idsize, color=ink_on(h.color))
        text.set_transform(trans)
        return [mark, text]


Legend.update_default_handler_map({BadgeHandle: _HandlerBadge()})


KEY_MARKER_PT = 3.5  # every categorical key's markers, one size across a figure (style.md, Page)


def key(
    ax: Axes,
    colors: Mapping[str, object],
    title: str | None = None,
    *,
    loc: str = "upper left",
    anchor: tuple[float, float] = (1.03, 1),
    markers: str | Mapping[str, str] = "o",
    labels: Sequence[str] | None = None,
    italic: bool = False,
    **kwargs,
) -> Legend:
    """Categorical key with its ``loc`` corner at ``anchor`` (axes fraction), by default right of ``ax``.

    By default it is top-aligned with ``ax``. Every key shares one marker size, and the handle is as wide as the
    marker, so markers sit flush with the key's edge. ``markers`` is one shape for all entries or a shape per entry
    (circles by default); a square is as large in area as a circle. ``labels`` replaces the entries' names;
    ``italic`` sets them in italics (gene names). Added as an artist, so an axes holds several; extra keyword
    arguments go to ``Legend`` (``ncols``, ``columnspacing``).
    """
    shape = {k: markers if isinstance(markers, str) else markers.get(k, "o") for k in colors}
    handles = [
        Line2D(
            [],
            [],
            marker=shape[k],
            ls="",
            color=c,
            markeredgecolor="none",
            markersize=KEY_MARKER_PT * (np.sqrt(np.pi) / 2 if shape[k] == "s" else 1),
        )
        for k, c in colors.items()
    ]
    leg = Legend(
        ax,
        handles,
        list(labels) if labels is not None else list(colors),
        title=title,
        loc=loc,
        bbox_to_anchor=anchor,
        borderaxespad=0,
        borderpad=0,
        alignment="left",
        handlelength=KEY_MARKER_PT / SIZES["text"],
        **kwargs,
    )
    if italic:
        for text in leg.get_texts():
            text.set_fontstyle("italic")
    ax.add_artist(leg)
    return leg
