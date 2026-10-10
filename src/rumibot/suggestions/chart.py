from __future__ import annotations

import io

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import FancyBboxPatch, Rectangle

from rumibot.common.theme import DANGER_HEX, SUCCESS_HEX, TRACK_HEX


def vote_shares(yes_votes: int, no_votes: int) -> tuple[int, int]:
    total = yes_votes + no_votes
    yes_share = round(yes_votes / total * 100) if total else 50
    return yes_share, 100 - yes_share


def render_vote_chart(yes_votes: int, no_votes: int) -> bytes:
    total = yes_votes + no_votes
    yes_ratio = yes_votes / total if total else 0.5
    no_ratio = no_votes / total if total else 0.5

    width_in, height_in, dpi = 6.0, 0.22, 200
    width_px, height_px = int(width_in * dpi), int(height_in * dpi)
    figure = Figure(figsize=(width_in, height_in), dpi=dpi, facecolor="none")
    figure.patch.set_alpha(0)
    axis = figure.add_axes((0, 0, 1, 1))
    axis.set_xlim(0, width_px)
    axis.set_ylim(0, height_px)
    axis.axis("off")
    axis.patch.set_alpha(0)

    bar_left = 8
    bar_height = 24
    bar_bottom = (height_px - bar_height) // 2
    bar_width = width_px - (bar_left * 2)
    inset = 2
    track = FancyBboxPatch(
        (bar_left, bar_bottom),
        bar_width,
        bar_height,
        boxstyle=f"round,pad=0,rounding_size={bar_height / 2}",
        facecolor=TRACK_HEX,
        edgecolor="none",
        zorder=1,
    )
    axis.add_patch(track)

    inner_left = bar_left + inset
    inner_bottom = bar_bottom + inset
    inner_width = bar_width - (inset * 2)
    inner_height = bar_height - (inset * 2)
    segments = (
        (inner_left, inner_width * yes_ratio, SUCCESS_HEX),
        (inner_left + inner_width * yes_ratio, inner_width * no_ratio, DANGER_HEX),
    )
    for left, width, color in segments:
        segment = Rectangle(
            (left, inner_bottom),
            width,
            inner_height,
            facecolor=color,
            edgecolor="none",
            zorder=2,
        )
        segment.set_clip_path(track)
        axis.add_patch(segment)

    output = io.BytesIO()
    FigureCanvasAgg(figure).print_png(output)
    figure.clear()
    return output.getvalue()
