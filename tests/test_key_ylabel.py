"""key: one marker size, equal-area squares, labels and italics; ylabel: flush with the letter."""

import matplotlib

matplotlib.use("Agg")
import numpy as np

import scifig as sf


def test_key_markers_labels_and_italics():
    fig = sf.new_figure(89, 50)
    ax = sf.add_axes_mm(fig, 5, 5, 40, 40)
    leg = sf.key(ax, {"a": "red", "b": "blue"}, title="T", markers={"b": "s"}, labels=["A", "B"], italic=True)
    sizes = [h.get_markersize() for h in leg.legend_handles]
    assert np.isclose(sizes[1] ** 2, np.pi / 4 * sizes[0] ** 2)  # the square's area equals the circle's
    assert [t.get_text() for t in leg.get_texts()] == ["A", "B"]
    assert all(t.get_fontstyle() == "italic" for t in leg.get_texts())
    sf.key(ax, {"c": "green"})
    assert sum(isinstance(a, matplotlib.legend.Legend) for a in ax.artists) == 2  # an axes holds several


def test_ylabel_left_edge_sits_at_the_letter():
    fig = sf.new_figure(89, 50)
    ax = sf.add_axes_mm(fig, 20, 5, 60, 40)
    sf.ylabel(ax, "Accuracy", 1)
    fig.canvas.draw()
    left = ax.yaxis.label.get_window_extent().x0 / fig.dpi / sf.MM
    assert abs(left - 1) < 0.1  # mm
