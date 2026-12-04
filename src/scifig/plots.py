"""Plots that scverse cannot draw into an mm-placed axes, drawn from tables computed elsewhere."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from matplotlib.axes import Axes
from matplotlib.collections import PathCollection
from matplotlib.lines import Line2D

from .layout import MM, _size_mm


def dotplot(
    ax: Axes,
    color,
    size,
    *,
    cmap: str = "Reds",
    vmin: float | None = None,
    vmax: float | None = None,
    italic: bool = False,
    key: Sequence[float] = (0.25, 0.5, 1.0),
) -> tuple[PathCollection, list[Line2D]]:
    """Dot plot of two tables of one shape, groups by features: dot color ``color``, area ``size``.

    ``size`` is a fraction in [0, 1]; a dot for 1 spans 0.9 of the row or column pitch, whichever is smaller. Rows
    sit at y = 0, 1, ... from the top. Pandas tables label rows by their index (`row_badges` replaces those labels)
    and columns by their columns, in italics with ``italic=True`` (gene names). For expression, ``sc.pl.dotplot``
    computes the same tables but builds its own axes, so cannot draw into one placed in mm::

        g = sc.get.aggregate(adata[:, genes], by, func=["mean", "count_nonzero"])
        mean = g.to_df("mean")
        size = g.to_df("count_nonzero").div(g.obs["n_obs_aggregated"], axis=0)
        color = (mean - mean.min()) / (mean.max() - mean.min())  # per gene, as standard_scale="var"

    Returns the mappable, for `colorbar`, and a dot handle per fraction in ``key``, for ``ax.legend(handles=...)``.

    Raises
    ------
    ValueError
        If ``color`` and ``size`` differ in shape.
    """
    c, s = np.asarray(color, dtype=float), np.asarray(size, dtype=float)
    if c.shape != s.shape:
        raise ValueError(f"`color` and `size` differ in shape: {c.shape} and {s.shape}.")
    n_r, n_c = c.shape
    ax.set_xlim(-0.5, n_c - 0.5)
    ax.set_ylim(n_r - 0.5, -0.5)
    ax.apply_aspect()  # a fixed aspect resizes the box to the limits: measure the box it will be drawn in
    fw, fh = _size_mm(ax.figure)
    box = ax.get_position()
    full = 0.9 * min(box.width * fw / n_c, box.height * fh / n_r) * MM * 72  # diameter for 1, pt
    yy, xx = np.meshgrid(np.arange(n_r), np.arange(n_c), indexing="ij")
    dots = ax.scatter(xx.ravel(), yy.ravel(), s=s.ravel() * full**2, c=c.ravel(), cmap=cmap, vmin=vmin, vmax=vmax, lw=0)
    table = hasattr(color, "columns")  # a pandas table, not an array or nested list
    columns = [str(g) for g in (color.columns if table else range(n_c))]
    ax.set_xticks(range(n_c), columns, rotation=90, fontstyle="italic" if italic else "normal")
    ax.set_yticks(range(n_r), [str(g) for g in (color.index if table else range(n_r))])
    ax.tick_params(length=0, pad=1)
    for spine in ax.spines.values():
        spine.set_visible(False)
    dot = {"marker": "o", "ls": "", "color": "black", "markeredgecolor": "none"}
    handles = [Line2D([], [], markersize=full * f**0.5, label=f"{f:.0%}", **dot) for f in key]
    return dots, handles
