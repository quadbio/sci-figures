"""Badges placed on data, badges as row labels, and the dot plot."""

import matplotlib

matplotlib.use("Agg")
import numpy as np
import pytest
from matplotlib.transforms import Affine2D

import scifig as sf


def _mm(ax, x, y, transform=None):
    """A point's position on the page, in mm."""
    to_mm = ax.figure.dpi_scale_trans.inverted() + Affine2D().scale(25.4)
    return to_mm.transform((transform or ax.transData).transform((x, y)))


def _clusters(n=400, seed=0):
    rng = np.random.default_rng(seed)
    xy = np.vstack([rng.normal(c, 0.3, (n, 2)) for c in [(0, 0), (4, 0), (4.2, 0.1)]])
    labels = np.repeat(["a", "b", "c"], n)
    return xy, labels


def _axes(xy, w=40, h=40):
    fig = sf.new_figure(89, 60)
    ax = sf.add_axes_mm(fig, 5, 5, w, h)
    ax.scatter(*xy.T, s=1)
    return ax


MARKS = {"a": ("C0", 1), "b": ("C1", 2), "c": ("C2", 3)}


def test_badges_sit_on_their_points_and_apart():
    xy, labels = _clusters()
    ax = _axes(xy)
    drawn = sf.place_badges(ax, xy, labels, MARKS)
    pos = {k: m.get_xydata()[0] for k, (m, _) in drawn.items()}
    assert np.hypot(*pos["a"]) < 0.5  # at its own cluster
    mm = [_mm(ax, *p) for p in pos.values()]
    # b and c overlap in the data, but their badges keep 1.1 diameters apart on the page
    assert min(np.hypot(*(p - q)) for i, p in enumerate(mm) for q in mm[i + 1 :]) >= 1.1 * 3.0 - 1e-6
    assert [t.get_text() for _, t in drawn.values()] == ["1", "2", "3"]
    assert all(m.get_markeredgecolor() == "white" for m, _ in drawn.values())


def test_badges_keep_clear_of_an_inset_and_skip_small_labels():
    xy, labels = _clusters()
    ax = _axes(xy)
    inset = sf.add_axes_mm(ax.figure, 5, 5 + 40 - 30, 15, 30)  # over cluster a, at the bottom-left
    drawn = sf.place_badges(ax, xy, labels, MARKS, keep_clear=[inset], min_points=401)
    assert drawn == {}
    drawn = sf.place_badges(ax, xy, labels, {"a": MARKS["a"]}, keep_clear=[inset])
    lo, hi = (_mm(ax, *corner, ax.figure.transFigure) for corner in inset.get_position().get_points())
    p = _mm(ax, *drawn["a"][0].get_xydata()[0])
    assert not ((lo - 1.65 < p) & (p < hi + 1.65)).all()  # half the gap between badges, outside the inset


def test_badges_need_room():
    xy, labels = _clusters()
    with pytest.raises(ValueError, match="No room"):
        sf.place_badges(_axes(xy, w=3, h=3), xy, labels, MARKS)


def test_row_badges_sit_left_of_the_axis_by_the_gap():
    fig = sf.new_figure(89, 60)
    ax = sf.add_axes_mm(fig, 20, 5, 40, 40)
    ax.barh(range(2), [1, 2])
    circles = sf.row_badges(ax, [("C0", 1), ("C1", 2)], gap=0.5)
    diamonds = sf.row_badges(ax, [("C0", 1), ("C1", 2)], marker="D", gap=0.5)
    fig.canvas.draw()
    assert list(ax.get_yticks()) == []
    axis_x = _mm(ax, 0, 0, ax.transAxes)[0]
    for (mark, _), row in zip(circles, range(2), strict=True):
        x, y = _mm(ax, *mark.get_xydata()[0], mark.get_transform())
        assert np.isclose(axis_x - x, 1.5 + 0.5)
        assert np.isclose(y, _mm(ax, 0, row)[1])
    x, _ = _mm(ax, *diamonds[0][0].get_xydata()[0], diamonds[0][0].get_transform())
    assert np.isclose(axis_x - x, 1.5 * np.sqrt(2) + 0.5)


def test_dotplot_sizes_and_labels():
    pd = pytest.importorskip("pandas")
    color = pd.DataFrame([[0.0, 1.0], [0.5, 0.2], [1.0, 0.0]], index=["x", "y", "z"], columns=["GENE1", "GENE2"])
    size = pd.DataFrame([[1.0, 0.25], [0.5, 0.0], [0.1, 1.0]], index=color.index, columns=color.columns)
    fig = sf.new_figure(89, 60)
    ax = sf.add_axes_mm(fig, 20, 20, 2 * 2.5, 3 * 3.0)  # pitch: 2.5 mm per column, 3 mm per row
    dots, handles = sf.dotplot(ax, color, size, italic=True)
    full = 0.9 * 2.5 / 25.4 * 72  # pt
    assert np.isclose(dots.get_sizes()[0], full**2)  # GENE1 in x: everyone
    assert np.isclose(dots.get_sizes()[1], 0.25 * full**2)
    assert [t.get_text() for t in ax.get_xticklabels()] == ["GENE1", "GENE2"]
    ax.xaxis.tick_top()  # names above stay in italics
    assert all(t.label2.get_fontstyle() == "italic" for t in ax.xaxis.get_major_ticks())
    assert [t.get_text() for t in ax.get_yticklabels()] == ["x", "y", "z"]
    assert [h.get_label() for h in handles] == ["25%", "50%", "100%"]
    assert np.isclose(handles[0].get_markersize() ** 2, 0.25 * full**2)
    assert dots.get_array()[0] == 0.0 and dots.norm.vmax == 1.0


def test_dotplot_refuses_tables_of_two_shapes():
    fig = sf.new_figure(89, 60)
    ax = sf.add_axes_mm(fig, 20, 20, 10, 10)
    with pytest.raises(ValueError, match="differ in shape"):
        sf.dotplot(ax, np.zeros((2, 3)), np.zeros((3, 2)))


def test_dotplot_numbers_the_rows_of_a_list():
    fig = sf.new_figure(89, 60)
    ax = sf.add_axes_mm(fig, 20, 20, 10, 10)
    sf.dotplot(ax, [[0.0, 1.0]], [[1.0, 0.5]])
    assert [t.get_text() for t in ax.get_yticklabels()] == ["0"]


def test_square_badges_keep_apart_on_the_diagonal():
    xy, labels = _clusters()
    ax = _axes(xy)
    drawn = sf.place_badges(ax, xy, labels, MARKS, marker="s")
    mm = [_mm(ax, *m.get_xydata()[0]) for m, _ in drawn.values()]
    for i, p in enumerate(mm):
        for q in mm[i + 1 :]:
            assert np.abs(p - q).max() >= 3.0  # squares of side 3 mm apart in x or y, at any angle
    assert np.isclose(sf.elements._reach("s"), np.sqrt(2))


def test_dotplot_measures_an_equal_aspect_box_after_its_limits():
    fig = sf.new_figure(89, 60)
    ax = sf.add_axes_mm(fig, 20, 20, 40, 10, aspect="equal")
    dots, _ = sf.dotplot(ax, np.zeros((1, 10)), np.ones((1, 10)))
    full = 0.9 * 4 / 25.4 * 72  # the box becomes 40 x 4 mm: 4 mm per row and column
    assert np.isclose(dots.get_sizes()[0], full**2)
