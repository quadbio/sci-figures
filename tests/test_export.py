"""save: exact size, preview, editable Arial only, raster dpi lowered to fit the size budget."""

import shutil

import matplotlib

matplotlib.use("Agg")
import numpy as np
import pytest

import scifig as sf


def test_pdf_and_preview(tmp_path, capsys):
    fig = sf.new_figure(89, 50)
    ax = sf.add_axes_mm(fig, 10, 5, 70, 35)
    ax.plot([0, 1], [0, 1])
    ax.set_xlabel("Time (h)")
    sf.panel_letter(fig, "a", 1, 1, title="Panel title", over=ax)
    (tmp_path / "src.md").write_text("**Fig. 1 | Title.**")
    out = sf.save(fig, tmp_path / "out" / "fig1", legend=tmp_path / "src.md")
    assert out.exists() and (out.parent / ".preview" / "fig1.png").exists()
    assert (out.parent / "fig1_legend.md").read_text() == "**Fig. 1 | Title.**"
    assert "89 x 50 mm" in capsys.readouterr().out


def test_other_font_refused(tmp_path):
    fig = sf.new_figure(89, 50)
    fig.text(0.5, 0.5, "DejaVu", family="DejaVu Sans")
    with pytest.raises(ValueError, match="fonts"):
        sf.save(fig, tmp_path / "f")


def test_core_fonts_cannot_bypass_the_font_check(tmp_path, monkeypatch):
    monkeypatch.setitem(matplotlib.rcParams, "pdf.use14corefonts", True)  # would write text as Type 1 core fonts
    fig = sf.new_figure(89, 50)
    fig.text(0.5, 0.5, "Arial")
    raw = sf.save(fig, tmp_path / "f").read_bytes()
    assert b"ArialMT" in raw and b"/Subtype /Type1" not in raw


@pytest.mark.skipif(not shutil.which("latex"), reason="needs TeX Live")
def test_latex_equation_accepted(tmp_path):
    fig = sf.new_figure(89, 50)
    fig.text(0.1, 0.5, r"$\underbrace{\lambda^2 \nabla^2 c}_{\text{diffusion}} = \mathrm{FGW}, 0.5$", usetex=True)
    sf.save(fig, tmp_path / "f")


def test_dpi_lowered_to_fit(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(sf.export, "MAX_FILE_MB", 0.05)
    fig = sf.new_figure(89, 50)
    ax = sf.add_axes_mm(fig, 5, 5, 40, 40)
    ax.imshow(np.random.default_rng(0).random((100, 100)))
    sf.save(fig, tmp_path / "f")
    assert "rasters at 1200 dpi" not in capsys.readouterr().out


def test_title_on_the_letter_line_centered_over_its_plot():
    fig = sf.new_figure(89, 50)
    ax = sf.add_axes_mm(fig, 20, 8, 60, 35)
    letter = sf.panel_letter(fig, "a", 1, 1, title="Title", over=ax)
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    lb, tb, ab = letter.get_window_extent(r), fig.artists[-1].get_window_extent(r), ax.get_window_extent(r)
    tol = 0.1 / 25.4 * fig.dpi  # 0.1 mm
    assert abs(lb.y0 - tb.y0) < tol
    assert abs((tb.x0 + tb.x1) / 2 - (ab.x0 + ab.x1) / 2) < tol
    with pytest.raises(ValueError, match="over"):
        sf.panel_letter(fig, "b", 1, 1, title="Title")


def test_dense_collections_rasterized(tmp_path, capsys):
    fig = sf.new_figure(89, 50)
    ax = sf.add_axes_mm(fig, 5, 5, 40, 40)
    rng = np.random.default_rng(0)
    dense = ax.scatter(*rng.random((2, 1000)))
    sparse = ax.scatter(*rng.random((2, 10)))
    mesh = ax.pcolormesh(rng.random((60, 60)))
    sf.save(fig, tmp_path / "f")
    assert dense.get_rasterized() and mesh.get_rasterized() and not sparse.get_rasterized()
    assert "Rasterized 2 collection(s)" in capsys.readouterr().out


def _two_panels():
    fig = sf.new_figure(120, 50)
    ax_a = sf.add_axes_mm(fig, 10, 10, 40, 30)
    ax_b = sf.add_axes_mm(fig, 70, 10, 40, 30)
    ax_a.plot([0, 1], [0, 1])
    ax_b.plot([0, 1], [1, 0])
    sf.panel_letter(fig, "a", 1, 1, title="First", over=ax_a)
    sf.panel_letter(fig, "b", 61, 1)
    return fig, ax_a, ax_b


def _svg_groups(path):
    import xml.etree.ElementTree as ET

    ns = "{http://www.w3.org/2000/svg}"
    figure = ET.parse(path).getroot().find(f"{ns}g")
    return {g.get("id"): [c.get("id") for c in g] for g in figure}, ET.parse(path).getroot()


def test_svg_groups_each_panel(tmp_path):
    fig, _, _ = _two_panels()
    out = sf.save(fig, tmp_path / "f", formats=("svg",))
    assert out.suffix == ".svg" and not (tmp_path / "f.pdf").exists() and (tmp_path / ".preview" / "f.png").exists()
    groups, root = _svg_groups(out)
    assert set(groups["panel_a"]) == {"axes_a", "letter_a", "title_a"}
    assert set(groups["panel_b"]) == {"axes_b", "letter_b"}
    assert set(groups) == {"panel_a", "panel_b"}  # nothing else at figure level, no page background
    families = {
        t.get("style").split("font-family: ")[1].split(";")[0] for t in root.iter("{http://www.w3.org/2000/svg}text")
    }
    assert families == {"'Arial', sans-serif"}


def test_svg_leaves_an_artist_spanning_panels_at_figure_level(tmp_path):
    from matplotlib.patches import ConnectionPatch

    fig, ax_a, ax_b = _two_panels()
    fig.add_artist(ConnectionPatch((1, 1), (0, 0), "data", "data", axesA=ax_a, axesB=ax_b))
    groups, _ = _svg_groups(sf.save(fig, tmp_path / "f", formats=("svg",)))
    assert list(groups)[-1].startswith("patch")  # the connector, outside both panel groups, drawn above them
    assert set(groups["panel_a"]) == {"axes_a", "letter_a", "title_a"}


def test_both_formats_and_invalid_formats(tmp_path):
    fig, _, _ = _two_panels()
    assert sf.save(fig, tmp_path / "f", formats=("pdf", "svg")).suffix == ".pdf"
    assert (tmp_path / "f.svg").exists()
    with pytest.raises(ValueError, match="formats"):
        sf.save(fig, tmp_path / "g", formats=("png",))


def test_svg_assigns_by_row_then_column(tmp_path):
    """An axes far right in the lower row belongs to its row's letter, even where a letter of the row above is
    nearer in a straight line."""
    fig = sf.new_figure(180, 100)
    sf.panel_letter(fig, "a", 1, 1)
    sf.panel_letter(fig, "b", 110, 1)
    sf.panel_letter(fig, "c", 60, 50)
    sf.add_axes_mm(fig, 150, 55, 20, 30)  # 40 mm right of b's column, 50 mm below it; 90 mm right of c
    groups, _ = _svg_groups(sf.save(fig, tmp_path / "f", formats=("svg",)))
    assert "axes_c" in groups["panel_c"] and "axes_b" not in groups["panel_b"]


@pytest.mark.parametrize("given", ["fig1.v2", "fig1.v2.pdf", "fig1.v2.svg"])
def test_names_with_dots_keep_them(tmp_path, given):
    fig, _, _ = _two_panels()
    out = sf.save(fig, tmp_path / given, formats=("pdf", "svg"))
    assert out == tmp_path / "fig1.v2.pdf"
    assert (tmp_path / "fig1.v2.svg").exists() and (tmp_path / ".preview" / "fig1.v2.png").exists()


def test_svg_refuses_other_fonts(tmp_path):
    fig, _, _ = _two_panels()
    fig.text(0.5, 0.5, "DejaVu", family="DejaVu Sans")
    with pytest.raises(ValueError, match="fonts other than Arial"):
        sf.save(fig, tmp_path / "f", formats=("svg",))
