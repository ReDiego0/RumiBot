from __future__ import annotations

import io

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import FancyBboxPatch

from rumibot.common.theme import SUCCESS_HEX, TRACK_HEX

SURVEY_COLOURS = ("#F2E243", "#38BDF8", "#A78BFA", "#34D399", "#FB7185")


def render_donut(counts: tuple[int, ...]) -> bytes:
    values = counts or (1,)
    colours = SURVEY_COLOURS[: len(values)] if counts else (TRACK_HEX,)
    figure = Figure(figsize=(3.2, 3.2), dpi=200, facecolor="none")
    figure.patch.set_alpha(0)
    axis = figure.add_axes((0, 0, 1, 1))
    axis.pie(
        values,
        colors=colours,
        startangle=90,
        counterclock=False,
        wedgeprops={"width": 0.34, "edgecolor": "none"},
    )
    axis.set_aspect("equal")
    axis.axis("off")
    output = io.BytesIO()
    FigureCanvasAgg(figure).print_png(output)
    figure.clear()
    return output.getvalue()


def render_participation(responded: int, total: int) -> bytes:
    ratio = min(max(responded / total if total else 0, 0), 1)
    width_in, height_in, dpi = 6.0, 0.22, 200
    width_px, height_px = int(width_in * dpi), int(height_in * dpi)
    figure = Figure(figsize=(width_in, height_in), dpi=dpi, facecolor="none")
    figure.patch.set_alpha(0)
    axis = figure.add_axes((0, 0, 1, 1))
    axis.set_xlim(0, width_px)
    axis.set_ylim(0, height_px)
    axis.axis("off")
    axis.patch.set_alpha(0)

    left, height = 8, 24
    bottom = (height_px - height) // 2
    width = width_px - left * 2
    track = FancyBboxPatch(
        (left, bottom),
        width,
        height,
        boxstyle=f"round,pad=0,rounding_size={height / 2}",
        facecolor=TRACK_HEX,
        edgecolor="none",
    )
    axis.add_patch(track)
    if ratio:
        filled = FancyBboxPatch(
            (left, bottom),
            width * ratio,
            height,
            boxstyle=f"round,pad=0,rounding_size={height / 2}",
            facecolor=SUCCESS_HEX,
            edgecolor="none",
        )
        filled.set_clip_path(track)
        axis.add_patch(filled)
    output = io.BytesIO()
    FigureCanvasAgg(figure).print_png(output)
    figure.clear()
    return output.getvalue()
