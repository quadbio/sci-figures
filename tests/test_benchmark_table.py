"""The benchmark table: scIB's aggregation, its checks, and what it draws."""

import matplotlib

matplotlib.use("Agg")
import matplotlib as mpl
import numpy as np
import pandas as pd
import pytest
from plottable.font import contrasting_font_color

import scifig as sf
from scifig.benchmark import _bytes, _seconds

BIO = ["Isolated labels", "KMeans NMI", "KMeans ARI", "Silhouette label", "cLISI"]
BATCH = ["BRAS", "iLISI", "KBET", "Graph connectivity"]
GROUPS = {"Bio conservation": BIO, "Batch correction": BATCH}
WEIGHTS = {"Bio conservation": 0.6, "Batch correction": 0.4}


def _scores(n=8, seed=0):
    rng = np.random.default_rng(seed)
    return pd.DataFrame(rng.uniform(0.05, 0.95, (n, 9)), index=[f"method {i}" for i in range(n)], columns=BIO + BATCH)


def _ax(w=183, h=100):
    fig = sf.new_figure(w + 4, h + 4)
    return sf.add_axes_mm(fig, 2, 2, w, h)


def _scib(scores, min_max_scale=False):
    """scib-metrics' own results table for these scores."""
    benchmark = pytest.importorskip("scib_metrics.benchmark")
    bm = benchmark.Benchmarker.__new__(benchmark.Benchmarker)
    results = scores.T.copy()
    results["Metric Type"] = ["Bio conservation"] * len(BIO) + ["Batch correction"] * len(BATCH)
    bm._results = results
    bm._batch_correction_metrics = bm._bio_conservation_metrics = object()
    out = bm.get_results(min_max_scale=min_max_scale, clean_names=False)
    return out.drop("Metric Type").astype(float)


@pytest.mark.parametrize("min_max_scale", [False, True])
def test_reproduces_scib_metrics(min_max_scale):
    scores = _scores()
    _, shown = sf.benchmark_table(_ax(), scores, GROUPS, WEIGHTS, min_max_scale=min_max_scale)
    expected = _scib(scores, min_max_scale).loc[shown.index, shown.columns]
    pd.testing.assert_frame_equal(shown, expected, check_names=False, check_dtype=False)


def test_aggregates_and_order():
    scores = _scores()
    _, shown = sf.benchmark_table(_ax(), scores, GROUPS, {"Bio conservation": 3, "Batch correction": 2})
    bio, batch = scores[BIO].mean(axis=1), scores[BATCH].mean(axis=1)
    np.testing.assert_allclose(shown["Total"], (0.6 * bio + 0.4 * batch)[shown.index])
    assert shown["Total"].is_monotonic_decreasing


def test_equal_weights_by_default():
    scores = _scores()
    _, shown = sf.benchmark_table(_ax(), scores, GROUPS)
    expected = (scores[BIO].mean(axis=1) + scores[BATCH].mean(axis=1)) / 2
    np.testing.assert_allclose(shown["Total"], expected[shown.index])


def test_one_desirable_has_no_total():
    scores = _scores()
    _, shown = sf.benchmark_table(_ax(130), scores, {"Bio conservation": BIO})
    assert "Total" not in shown
    assert shown["Bio conservation"].is_monotonic_decreasing


def test_scores_outside_unit_interval_raise_unless_scaled():
    scores = _scores()
    scores.iloc[0, 0] = 1.5
    with pytest.raises(ValueError, match=r"Isolated labels \(0\.\d+ to 1\.5\)"):
        sf.benchmark_table(_ax(), scores, GROUPS, WEIGHTS)
    _, shown = sf.benchmark_table(_ax(), scores, GROUPS, WEIGHTS, min_max_scale=True)
    assert shown[BIO + BATCH].min().min() == 0 and shown[BIO + BATCH].max().max() == 1


@pytest.mark.parametrize(
    "groups,weights,match",
    [
        ({"Bio conservation": [*BIO, "Unknown"]}, None, "not in `scores`"),
        ({"A": BIO, "B": [BIO[0]]}, None, "more than one desirable"),
        (GROUPS, {"Bio conservation": 1.0}, "`weights` names"),
        ({"KBET": BIO, "Batch correction": BATCH}, None, r"distinct.*\['KBET'\]"),
        ({"Total": BIO, "Batch correction": BATCH}, None, r"distinct.*\['Total'\]"),
        ({"Time": BIO, "Batch correction": BATCH}, None, r"distinct.*\['Time'\]"),
        (GROUPS, {"Bio conservation": 0, "Batch correction": 0}, "positive sum"),
        (GROUPS, {"Bio conservation": 1, "Batch correction": -0.5}, "non-negative"),
        (GROUPS, {"Bio conservation": 1, "Batch correction": np.inf}, "finite"),
    ],
)
def test_bad_groups_or_weights_raise(groups, weights, match):
    with pytest.raises(ValueError, match=match):
        sf.benchmark_table(_ax(), _scores(), groups, weights)


def test_missing_score_is_skipped_named_and_left_empty():
    scores = _scores()
    scores.loc["method 3", "KBET"] = np.nan
    with pytest.warns(UserWarning, match="method 3: KBET"):
        tab, shown = sf.benchmark_table(_ax(), scores, GROUPS, WEIGHTS)
    assert shown.loc["method 3", "Batch correction"] == pytest.approx(scores.loc["method 3", BATCH].mean())
    row = list(shown.index).index("method 3")
    assert tab.get_column("KBET").cells[row].text.get_text() == ""


def test_bar_labels_contrast_inside_and_keep_the_ink_after():
    scores = _scores(n=12, seed=3)
    tab, shown = sf.benchmark_table(_ax(h=110), scores, GROUPS, WEIGHTS)
    outside = 0
    for col in ("Bio conservation", "Batch correction", "Total"):
        for cell, value in zip(tab.get_column(col).cells, shown[col], strict=True):
            (text,) = cell.axes_inset.texts
            if text.get_position()[0] < value:
                expected = contrasting_font_color(mpl.cm.YlGnBu(value))
            else:
                expected = mpl.rcParams["text.color"]
                outside += 1
            assert mpl.colors.same_color(text.get_color(), expected), (col, value)
    assert outside, "no label after a bar: the data do not cover that case"


def test_resources_are_drawn_but_never_scored():
    scores = _scores()
    time = pd.Series(np.geomspace(3, 12_000, len(scores)), index=scores.index)
    memory = pd.Series(np.geomspace(2e6, 7.3e9, len(scores)), index=scores.index)
    tab, shown = sf.benchmark_table(_ax(), scores, GROUPS, WEIGHTS, time=time.drop("method 0"), memory=memory)
    _, plain = sf.benchmark_table(_ax(), scores, GROUPS, WEIGHTS)
    pd.testing.assert_frame_equal(shown, plain)
    labels = [t.get_text() for cell in tab.get_column("Time").cells for t in cell.axes_inset.texts]
    assert len(labels) == len(scores) - 1  # the method without a time gets an empty cell
    assert "3.3 h" in labels


def test_zero_resource_is_labelled_inside_the_axis():
    scores = _scores()
    time = pd.Series(np.geomspace(3, 12_000, len(scores)), index=scores.index)
    time.iloc[0] = 0
    tab, shown = sf.benchmark_table(_ax(), scores, GROUPS, WEIGHTS, time=time)
    cell = tab.get_column("Time").cells[list(shown.index).index(time.index[0])]
    (text,) = cell.axes_inset.texts
    assert text.get_text() == "0 s"
    assert cell.axes_inset.get_xlim()[0] <= text.get_position()[0]


@pytest.mark.parametrize("value,label", [(3, "3 s"), (59.6, "1 min"), (3599, "1.0 h"), (12_000, "3.3 h")])
def test_seconds(value, label):
    assert _seconds(value) == label


@pytest.mark.parametrize("value,label", [(2e6, "2 MB"), (999.6e6, "1.0 GB"), (7.3e9, "7.3 GB")])
def test_bytes(value, label):
    assert _bytes(value) == label


def test_group_headings_fit_over_their_columns():
    scores = pd.DataFrame({"x": [0.2, 0.8], "y": [0.5, 0.4]}, index=["a", "b"])
    groups = {"A very long desirable name": ["x"], "Another long desirable": ["y"]}
    tab, _ = sf.benchmark_table(_ax(150, 40), scores, groups)
    fig = tab.ax.figure
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    boxes = [t.get_window_extent(renderer) for t in tab.ax.texts if t.get_text() in groups]
    assert len(boxes) == 2
    assert not boxes[0].overlaps(boxes[1])


def test_too_small_axes_raise_with_the_size_needed():
    with pytest.raises(ValueError, match=r"needs axes of at least \d+ x \d+ mm; these are 80 x 40 mm"):
        sf.benchmark_table(_ax(80, 40), _scores(), GROUPS, WEIGHTS)
