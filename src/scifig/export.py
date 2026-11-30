"""Export: one PDF or SVG per figure with editable Arial text, plus a PNG preview."""

from __future__ import annotations

import re
import shutil
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

import matplotlib as mpl
from matplotlib.collections import Collection, QuadMesh
from matplotlib.figure import Figure

from .layout import MM, _size_mm, panels
from .style import FONT, RASTER_DPI

MAX_FILE_MB = 5.0
# Figures are vector graphics with editable text; raster output is only the PNG preview, for checking.
VECTOR_FORMATS = ("pdf", "svg")
DPI_STEPS = (RASTER_DPI, 900, 600, 450, 300)  # tried in order; 300 is Nature's minimum
RASTER_MIN_VERTICES = 10_000  # collections drawing more vertices are rasterized: about 400 points, or long outlines


def _vertices(c: Collection) -> int:
    """Vertices a collection draws: its marker's times its points for a scatter, else its paths'."""
    if isinstance(c, QuadMesh):
        h, w = c.get_coordinates().shape[:2]
        return (h - 1) * (w - 1) * 4
    paths, n_offsets = c.get_paths(), len(c.get_offsets())
    if len(paths) == 1 and n_offsets > 1:
        return len(paths[0].vertices) * n_offsets
    return sum(len(p.vertices) for p in paths)


def _rasterize_dense(fig: Figure) -> int:
    """Rasterize each collection drawing more than ``RASTER_MIN_VERTICES`` vertices; return their number."""
    n = 0
    for c in fig.findobj(Collection):
        if _vertices(c) > RASTER_MIN_VERTICES and not c.get_rasterized():
            c.set_rasterized(True)
            n += 1
    return n


def _scale_bars(fig: Figure) -> list[str]:
    """Page length of each ``scale_bar``; raises if its axes scale x and y differently."""
    fig.canvas.draw()  # equal aspect resizes axes at draw time
    out = []
    for ax in fig.axes:
        for bar in ax.artists:
            meta = getattr(bar, "_scifig", None)
            if meta is None:
                continue
            o, x1, y1 = ax.transData.transform([(0, 0), (1, 0), (0, 1)])
            mm_x, mm_y = abs(x1[0] - o[0]) / fig.dpi / MM, abs(y1[1] - o[1]) / fig.dpi / MM
            if abs(mm_x - mm_y) > 0.01 * max(mm_x, mm_y):
                raise ValueError(
                    f"Scale bar {meta['length']:g} {meta['unit']}: x and y scales differ; set ax.set_aspect('equal')."
                )
            out.append(
                f"Scale bar {meta['length']:g} {meta['unit']} = {meta['data_length'] * mm_x:.2f} mm on the page."
            )
    return out


SVG_NAMESPACES = {
    "": "http://www.w3.org/2000/svg",
    "xlink": "http://www.w3.org/1999/xlink",
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "cc": "http://creativecommons.org/ns#",
    "dc": "http://purl.org/dc/elements/1.1/",
}


def _save_svg(fig: Figure, path: Path, dpi: int) -> None:
    """Write an SVG with one group per panel, ``panel_<letter>``, its text naming Arial only and no page background.

    Illustrator opens each group as one object named after its panel ("panel a"); it would fail on fallback fonts
    it lacks.
    """
    fig.canvas.draw()
    counts, members, gids = Counter(), {}, {}
    for artist, (letter, role) in panels(fig).items():
        counts[letter, role] += 1
        n = counts[letter, role]
        gid = f"{role}_{letter}" + (str(n) if n > 1 else "")
        gids[artist], members[gid] = artist.get_gid(), letter
        artist.set_gid(gid)
    visible = fig.patch.get_visible()
    fig.patch.set_visible(False)  # the page background would arrive as an object of its own
    try:
        with mpl.rc_context({"svg.fonttype": "none", "font.sans-serif": [FONT]}):
            fig.savefig(path, dpi=dpi)
    finally:
        fig.patch.set_visible(visible)
        for artist, gid in gids.items():
            artist.set_gid(gid)
    for prefix, uri in SVG_NAMESPACES.items():
        ET.register_namespace(prefix, uri)
    tree = ET.parse(path)
    figure = tree.getroot().find(f"{{{SVG_NAMESPACES['']}}}g")
    groups = {}
    for child in list(figure):
        letter = members.get(child.get("id"))
        if letter is None:
            continue
        if letter not in groups:
            groups[letter] = ET.Element(f"{{{SVG_NAMESPACES['']}}}g", id=f"panel_{letter}")
            figure.insert(list(figure).index(child), groups[letter])
        figure.remove(child)
        groups[letter].append(child)
    # one group per panel can't keep an artist between a panel's members; artists outside every panel (zoom
    # connectors) are drawn above all panels instead, a predictable order
    for child in [c for c in figure if c not in groups.values()]:
        figure.remove(child)
        figure.append(child)
    fonts = {
        text.get("style", "").split("font-family: ")[-1].split(";")[0].split(",")[0].strip(" '\"")
        for text in tree.getroot().iter(f"{{{SVG_NAMESPACES['']}}}text")
    }
    if fonts - {FONT}:
        raise ValueError(f"{path.name} names fonts other than {FONT}: {sorted(fonts - {FONT})}.")
    tree.write(path, xml_declaration=True, encoding="utf-8")


def save(
    fig: Figure,
    path: str | Path,
    legend: str | Path | None = None,
    dpi: int | None = None,
    formats: tuple[str, ...] = ("pdf",),
) -> Path:
    """Write ``path`` in ``formats`` ("pdf", "svg") and ``<dir>/.preview/<name>.png``; return the first format's path.

    Prints size, raster dpi and scale bars. Collections drawing more than ``RASTER_MIN_VERTICES`` vertices (dense
    scatters, cell outlines) are rasterized. Rasters are written at the first of ``DPI_STEPS`` that keeps the PDF
    within ``MAX_FILE_MB`` (or at ``dpi``). Raises if the PDF holds fonts other than Arial or Type 3 fonts, which are
    not editable. The SVG, for editing in Illustrator, groups each panel's artists (``_save_svg``); its text names
    Arial without embedding it. ``legend``, the legend kept with the script, is copied next to the figure as
    ``<name>_legend.md``.
    """
    if not formats or set(formats) - set(VECTOR_FORMATS):
        raise ValueError(f"`formats` must be vector formats, {VECTOR_FORMATS}, got {formats}; the PNG is the preview.")
    path = Path(path)
    if path.suffix in {".pdf", ".svg"}:  # only a figure extension: "fig1.v2" keeps its dot
        path = path.with_suffix("")
    name = path.name
    path.parent.mkdir(parents=True, exist_ok=True)
    if legend is not None:
        dest = path.with_name(f"{name}_legend.md")
        if Path(legend).resolve() != dest.resolve():
            shutil.copyfile(legend, dest)
    report = _scale_bars(fig)
    if n := _rasterize_dense(fig):
        report.append(f"Rasterized {n} collection(s) of more than {RASTER_MIN_VERTICES} vertices.")
    w, h = _size_mm(fig)
    if "svg" in formats:
        svg = path.with_name(f"{name}.svg")
        for d in [dpi] if dpi else DPI_STEPS:  # like the PDF's: SVG stores rasters as base64, a third larger
            _save_svg(fig, svg, d)
            mb = svg.stat().st_size / 1e6
            if mb <= MAX_FILE_MB:
                break
        print(f"{svg.name}: {w:.0f} x {h:.0f} mm, {mb:.2f} MB, rasters at {d} dpi.")
        if mb > MAX_FILE_MB:
            print(f"Above {MAX_FILE_MB:g} MB: rasterize dense scatters, subsample points or use smaller markers.")
    if "pdf" in formats:
        _save_pdf(fig, path.with_name(f"{name}.pdf"), dpi, report)
    else:
        print(*report, sep="\n")
    preview = path.parent / ".preview" / f"{name}.png"
    preview.parent.mkdir(exist_ok=True)
    fig.savefig(preview, dpi=300)
    return path.with_name(f"{name}.{formats[0]}")


def _save_pdf(fig: Figure, path: Path, dpi: int | None, report: list[str]) -> None:
    """Write the PDF at the first raster dpi within the size budget; check its fonts; print its size."""
    for d in [dpi] if dpi else DPI_STEPS:
        with mpl.rc_context({"pdf.use14corefonts": False}):  # so Type 1 fonts can only come from LaTeX
            fig.savefig(path, dpi=d)
        mb = path.stat().st_size / 1e6
        if mb <= MAX_FILE_MB:
            break
    raw = path.read_bytes()
    # Type 1 fonts come only from LaTeX equations (usetex=True); all other text must be Arial.
    fonts = re.findall(rb"/Subtype\s*/(?!Type1\b)\w+\s*/BaseFont\s*/([\w+\-,]+)", raw)
    fonts = {f.decode(errors="ignore") for f in fonts}
    if re.search(rb"/Subtype\s*/Type3", raw) or any(FONT not in f for f in fonts):
        raise ValueError(f"{path.name} embeds non-editable or non-{FONT} fonts: {sorted(fonts)}.")
    w, h = _size_mm(fig)
    print(f"{path.name}: {w:.0f} x {h:.0f} mm, {mb:.2f} MB, rasters at {d} dpi.", *report, sep="\n")
    if mb > MAX_FILE_MB:
        print(f"Above {MAX_FILE_MB:g} MB: rasterize dense scatters, subsample points or use smaller markers.")
