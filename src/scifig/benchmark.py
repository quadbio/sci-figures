"""A multi-metric benchmark as a table, the way scib-metrics draws its results."""

from __future__ import annotations

import warnings
from collections.abc import Callable, Mapping, Sequence

import matplotlib as mpl
import numpy as np
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextToPath
from plottable import ColumnDefinition, Table
from plottable.cmap import normed_cmap
from plottable.font import contrasting_font_color
from plottable.plots import bar

from .layout import MM, _size_mm
from .style import LINEWIDTHS, SIZES

AGGREGATE = "Aggregate score"
RESOURCES = "Resources"
CIRCLE_PAD = 0.25  # scib-metrics' circle padding, in font sizes
GAP = 1.0  # mm between neighbouring columns' content
RESOURCE_BAR = 8.0  # mm of a resource cell for its bar


def benchmark_table(
    ax: Axes,
    scores: pd.DataFrame,
    groups: Mapping[str, Sequence[str]],
    weights: Mapping[str, float] | None = None,
    *,
    time: pd.Series | None = None,
    memory: pd.Series | None = None,
    min_max_scale: bool = False,
    total: str = "Total",
) -> tuple[Table, pd.DataFrame]:
    """Benchmark table: methods by metrics, grouped into desirables, with their weighted total.

    Follows scib-metrics' ``Benchmarker.plot_results_table``: ``groups={"Bio conservation": [...],
    "Batch correction": [...]}`` with ``weights={"Bio conservation": 0.6, "Batch correction": 0.4}`` reproduces its
    table and ``Total``. It differs in that:

    - it draws any benchmark, not only embeddings: any number of desirables, each scored by any number of metrics,
      weighted by ``weights`` (scIB fixes two desirables, weighted 0.6 and 0.4), under a total named ``total``;
    - it adds optional time and memory columns;
    - it checks its input: scores outside [0, 1] and clashing names raise, and missing scores raise a warning;
    - it draws into a given axes at the figure's text size and line widths, sizing columns to their content, where
      scIB makes its own figure at 10 pt;
    - the label after a short aggregate bar keeps the text color (scIB draws it in the bar's contrasting color,
      which can be white on white).

    - **Scores are the caller's.** Each metric must lie in [0, 1] with higher better, as scib-metrics' metric
      functions return them; nothing is rescaled unless ``min_max_scale``, scIB's option, scales each metric to
      [0, 1] across the methods shown, before the aggregates are computed.
    - **Aggregates.** A desirable's score is the mean of its metrics; the total, drawn only for more than one
      desirable, is the mean of the desirables weighted by ``weights`` (equal if None), normalised to sum to 1.
      Rows are sorted by the total, or by the only desirable.
    - **Missing scores** (NaN) are skipped by the means, as in scIB, so a method's other metrics in that desirable
      weigh more; a warning names them, and their cells stay empty.
    - **Colors**, as in scIB: each metric's circles on PRGn over its median ± 2.5 SD across methods; the aggregate
      bars on YlGnBu over [0, 1].
    - **Resources**, if given: ``time`` in seconds and ``memory`` in bytes per method, lower is better, drawn as
      bars on a log scale after the total; they never enter it.

    The table fills ``ax``: each column gets the width its title and values need, the header the height of its
    titles, and any room left is shared out in proportion; titles wrap at every space.

    Returns the plottable table and the scores it shows (metrics, desirables and total, in the order drawn).

    Raises
    ------
    ValueError
        If a metric is missing from ``scores``, sits in two desirables or, without ``min_max_scale``, lies outside
        [0, 1]; if metrics, desirables and the total share a name, or take "Method", "Time" or "Memory"; if
        ``weights`` does not name exactly the desirables, or has a negative or non-finite weight or a zero sum; or if
        ``ax`` is too small for the table, with the size it needs.
    """
    metrics = [m for ms in groups.values() for m in ms]
    if missing := [m for m in metrics if m not in scores.columns]:
        raise ValueError(f"Metrics not in `scores`: {missing}.")
    if len(set(metrics)) < len(metrics):
        raise ValueError("A metric sits in more than one desirable.")
    names = pd.Series([*metrics, *groups, total, "Method", "Time", "Memory"])
    if clash := sorted(set(names[names.duplicated()])):
        raise ValueError(
            f"Metrics, desirables and the total need names distinct from each other and from "
            f"'Method', 'Time' and 'Memory': {clash}."
        )
    if weights is None:
        weights = dict.fromkeys(groups, 1.0)
    if set(weights) != set(groups):
        raise ValueError(f"`weights` names {sorted(weights)}, the desirables are {sorted(groups)}.")
    w = pd.Series(weights, dtype=float)
    if not (np.isfinite(w).all() and (w >= 0).all() and w.sum() > 0):
        raise ValueError(f"Weights must be finite and non-negative, with a positive sum: {dict(weights)}.")

    shown = scores[metrics].astype(float)
    if min_max_scale:  # scib-metrics: sklearn's MinMaxScaler, per metric across methods
        span = shown.max() - shown.min()
        shown = (shown - shown.min()) / span.where(span > 0, 1)
    else:
        low, high = shown.min(), shown.max()
        if bad := [f"{m} ({low[m]:.3g} to {high[m]:.3g})" for m in metrics if low[m] < 0 or high[m] > 1]:
            raise ValueError(f"Scores must lie in [0, 1], higher better: {', '.join(bad)}.")
    if gaps := [f"{method}: {m}" for (method, m), gap in shown.isna().stack().items() if gap]:
        warnings.warn(f"Missing scores, skipped by their desirable's mean as in scIB: {'; '.join(gaps)}.", stacklevel=2)

    for desirable, ms in groups.items():
        shown[desirable] = shown[list(ms)].mean(axis=1)
    sort_by = next(iter(groups))
    if len(groups) > 1:
        shown[total] = shown[list(groups)].mul(w / w.sum()).sum(axis=1, min_count=len(groups))
        sort_by = total
    shown = shown.sort_values(sort_by, ascending=False)
    aggregates = [c for c in shown.columns if c not in metrics]
    resources: dict[str, tuple[pd.Series, Callable[[float], str]]] = {}
    for name, values, unit in (("Time", time, _seconds), ("Memory", memory, _bytes)):
        if values is not None:
            resources[name] = (values.reindex(shown.index).astype(float), unit)

    # Widths and header height from the content, in mm; then in plottable's units: one row, and mm of axes.
    need = {"Method": max(_mm(str(n), "bold") for n in [*shown.index, "Method"]) + GAP}
    need |= {m: max(_mm(_title(m)), _circle_mm()) + GAP for m in metrics}
    need |= {c: max(_mm(_title(c)), 2.2 * _mm("0.00")) + GAP for c in aggregates}
    for name, (values, unit) in resources.items():
        need[name] = max(_mm(name), max((_mm(unit(v)) for v in values.dropna()), default=0) + RESOURCE_BAR) + GAP
    headings = {**groups, AGGREGATE: aggregates, RESOURCES: list(resources)}
    for heading, members in headings.items():  # a group's columns together span its heading
        if short := (_mm(heading) + GAP - sum(need[c] for c in members)) if members else 0:
            for c in members:
                need[c] += max(short, 0) / len(members)
    header = max(_title(c).count("\n") + 1 for c in need) * _line_mm() + GAP
    fw, fh = _size_mm(ax.figure)
    box = ax.get_position()
    width, height = box.width * fw, box.height * fh
    row = _circle_mm() + GAP / 2
    need_w, need_h = sum(need.values()), header + (len(shown) + 1) * row  # + 1: the group titles' row
    if need_w > width or need_h > height:
        raise ValueError(
            f"The table needs axes of at least {need_w:.0f} x {need_h:.0f} mm; these are {width:.0f} x {height:.0f} mm."
        )
    pitch = (height - header) / (len(shown) + 1)
    widths = {c: n * width / need_w for c, n in need.items()}

    columns = [ColumnDefinition("Method", width=widths["Method"], textprops={"ha": "left", "weight": "bold"})]
    columns += [
        ColumnDefinition(
            m,
            title=_title(m),
            width=widths[m],
            textprops={"ha": "center", "bbox": {"boxstyle": "circle", "pad": CIRCLE_PAD}},
            cmap=normed_cmap(shown[m], cmap=mpl.cm.PRGn, num_stds=2.5),
            group=desirable,
            formatter=_two_decimals,
        )
        for desirable, ms in groups.items()
        for m in ms
    ]
    columns += [
        ColumnDefinition(
            c,
            title=_title(c),
            width=widths[c],
            plot_fn=_score_bar,
            group=AGGREGATE,
            border="left" if i == 0 else None,
        )
        for i, c in enumerate(aggregates)
    ]
    columns += [
        ColumnDefinition(
            name,
            width=widths[name],
            plot_fn=_log_bar,
            plot_kw={"limits": _decades(values), "unit": unit, "bar_share": RESOURCE_BAR / need[name]},
            group=RESOURCES,
            border="left" if i == 0 else None,
        )
        for i, (name, (values, unit)) in enumerate(resources.items())
    ]

    table = shown.assign(**{name: values for name, (values, _) in resources.items()})
    table.insert(0, "Method", table.index.astype(str))
    tab = Table(
        table,
        ax=ax,
        index_col="Method",
        column_definitions=columns,
        textprops={"fontsize": SIZES["text"], "ha": "center"},
        cell_kw={"linewidth": 0, "edgecolor": "k"},
        col_label_cell_kw={"height": header / pitch},
        row_dividers=True,
        footer_divider=True,
        row_divider_kw={"linewidth": LINEWIDTHS["thin"], "linestyle": (0, (1, 5))},
        col_label_divider_kw={"linewidth": LINEWIDTHS["axis"], "linestyle": "-"},
        footer_divider_kw={"linewidth": LINEWIDTHS["axis"], "linestyle": "-"},
        column_border_kw={"linewidth": LINEWIDTHS["axis"], "linestyle": "-"},
    )
    ax.set_ylim(len(shown), -header / pitch - 1)  # plottable sets limits for a header one row high
    # Circles only: the other cells' text sits on the (transparent) axes, which plottable would read as dark.
    tab.autoset_fontcolors(colnames=metrics)
    return tab, shown


def _title(name: str) -> str:
    return name.replace(" ", "\n")


def _two_decimals(value: float) -> str:
    return "" if np.isnan(value) else f"{value:.2f}"


def _score_bar(ax: Axes, val: float, **kwargs):
    """scib-metrics' aggregate bar: its label inside a long bar contrasts with it, after a short one keeps the ink."""
    if np.isnan(val):
        ax.axis("off")
        return None
    cmap = mpl.cm.YlGnBu
    inside = val >= 0.5  # plottable's `bar` labels a bar shorter than half its axis after it
    color = contrasting_font_color(cmap(val)) if inside else mpl.rcParams["text.color"]
    textprops = {"fontsize": SIZES["text"], "color": color}
    return bar(ax, val, cmap=cmap, annotate=True, height=0.9, formatter="{:.2f}", textprops=textprops)


def _log_bar(ax: Axes, val: float, *, limits: tuple[float, float], unit, bar_share: float, **kwargs):
    """A resource on a log axis: ``limits`` span the left ``bar_share`` of the cell, the label follows the bar."""
    ax.axis("off")
    if np.isnan(val):
        return None
    lo, hi = limits
    ax.set_xscale("log")
    ax.set_xlim(lo, lo * (hi / lo) ** (1 / bar_share))
    ax.set_ylim(0, 1)
    end = max(val, lo)  # a value below the axis (zero) gets its label at the axis start, without a bar
    bars = ax.barh(0.5, end - lo, left=lo, height=0.9, color="0.75", lw=0)
    ax.text(end * (hi / lo) ** 0.03, 0.5, unit(val), ha="left", va="center", fontsize=SIZES["text"])
    return bars


def _decades(values: pd.Series) -> tuple[float, float]:
    """Whole decades around the positive values."""
    v = values[values > 0]
    if v.empty:
        return 1.0, 10.0
    lo, hi = np.floor(np.log10(v.min())), np.ceil(np.log10(v.max()))
    return 10.0**lo, 10.0 ** max(hi, lo + 1)


def _seconds(s: float) -> str:
    """Seconds below a minute, minutes below an hour, else hours; by the rounded value, so never "60 min"."""
    if round(s) < 60:
        return f"{s:.0f} s"
    if round(s / 60) < 60:
        return f"{s / 60:.0f} min"
    return f"{s / 3600:.1f} h"


def _bytes(b: float) -> str:
    """MB below a GB, else GB (powers of 1000)."""
    if round(b / 1e6) < 1000:
        return f"{b / 1e6:.0f} MB"
    return f"{b / 1e9:.1f} GB"


def _mm(text: str, weight: str = "normal") -> float:
    """Width of the widest line of ``text`` at the text size, in mm."""
    font = FontProperties(size=SIZES["text"], weight=weight)
    t2p = TextToPath()
    return max(t2p.get_text_width_height_descent(line, font, ismath=False)[0] for line in text.split("\n")) / 72 / MM


def _line_mm() -> float:
    return 1.2 * SIZES["text"] / 72 / MM


def _circle_mm() -> float:
    """Diameter of a metric's circle: its value with the circle's padding on both sides."""
    return _mm("0.00") + 2 * CIRCLE_PAD * SIZES["text"] / 72 / MM
