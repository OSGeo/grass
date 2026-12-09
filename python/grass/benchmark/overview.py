# MODULE:    grass.benchmark
#
# AUTHOR(S): Vaclav Petras <wenzeslaus gmail com>
#
# PURPOSE:   Benchmarking for GRASS modules
#
# SPDX-FileCopyrightText: 2026 Vaclav Petras
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Overview figure of nprocs benchmarks for the Performance sections of manuals"""

import math
import statistics

from .plots import get_pyplot

# Background of the manual pages, so that the figure has no visible border.
BACKGROUND = "#f7f7f7"
# Colors of the GRASS brand, light to dark, by the number of series.
SERIES_COLORS = {
    1: ["#4cb05b"],
    2: ["#4cb05b", "#00393f"],
    3: ["#4cb05b", "#088b36", "#00393f"],
    4: ["#4cb05b", "#088b36", "#27575c", "#002024"],
    5: ["#4cb05b", "#088b36", "#27575c", "#00393f", "#002024"],
}
# Grays for text, secondary text, grid, axis and reference lines, and data.
INK = "#021905"
MUTED = "#657466"
GRID = "#e0e3e1"
AXIS = "#a5ada5"
DATA = "#d5d9d6"
FONT_SIZE = 8.5
# Label of the nprocs axis by what nprocs counts.
UNIT_LABELS = {"thread": "Threads (nprocs)", "process": "Processes (nprocs)"}
MULTIPLICATION_SIGN = "\N{MULTIPLICATION SIGN}"


def _series_colors(count):
    """Colors for a number of series, light for the first, dark for the last.

    Up to five series, the colors are fixed. More series are meant to be
    read as a continuum, so they get colors spaced evenly between the five,
    and neighbors are then too close to tell apart without labels.
    """
    if count in SERIES_COLORS:
        return SERIES_COLORS[count]
    from matplotlib.colors import (  # pylint: disable=import-outside-toplevel
        LinearSegmentedColormap,
        to_hex,
    )

    colormap = LinearSegmentedColormap.from_list("series", SERIES_COLORS[5])
    return [to_hex(colormap(i / (count - 1))) for i in range(count)]


def _format_seconds(value):
    """Time with two significant digits, or whole seconds: 0.52 s, 4.8 s, 155 s."""
    # The thresholds are where the rounded value reaches the next format.
    if value >= 9.95:
        return f"{value:.0f} s"
    if value >= 0.995:
        return f"{value:.1f} s"
    return f"{value:.2g} s"


def _format_memory(value):
    """Decimal MB or GB of a size in MiB, as file sizes are usually shown."""
    size = value * 2**20
    if size >= 999.5e6:
        return f"{size / 1e9:.1f} GB"
    return f"{size / 1e6:.0f} MB"


def _format_speedup(value):
    """Speedup rounded as it would be in a text: 3.4 or 12 times."""
    if value >= 9.5:
        return f"{value:.0f}{MULTIPLICATION_SIGN}"
    return f"{value:.1f}{MULTIPLICATION_SIGN}"


def _nice_ticks(top):
    """Ticks from 1 to *top* at a step from doubling numbers, at most 5 steps."""
    step = 1
    while top / step > 5:
        step *= 2
    ticks = [1, *range(step, top + 1, step)] if step > 1 else list(range(1, top + 1))
    if ticks[-1] != top:
        ticks.append(top)
    return ticks


def _spread(values, gap):
    """Move label positions apart so that neighbors are at least *gap* apart.

    The positions keep their order and their mean.
    """
    order = sorted(range(len(values)), key=values.__getitem__)
    placed = []
    for i in order:
        placed.append(max(values[i], placed[-1] + gap) if placed else values[i])
    shift = (sum(placed) - sum(values[i] for i in order)) / len(order)
    result = [0] * len(values)
    for i, position in zip(order, placed, strict=True):
        result[i] = position - shift
    return result


def _series_from_result(result):
    """Medians, runs, and memory of one result for plotting."""
    times = [statistics.median(runs) for runs in result.all_times]
    memory = None
    all_memory = getattr(result, "all_max_memory", None)
    if all_memory and all(value is not None for runs in all_memory for value in runs):
        memory = max(max(runs) for runs in all_memory)
    return {
        "label": result.label,
        "short": getattr(result, "short_label", result.label),
        "nprocs": list(result.nprocs),
        "walls": result.all_times,
        "time": times,
        "memory": memory,
        "data": getattr(result, "data_size", None),
    }


def _style_axes(axes):
    """Recessive grid and axes in the colors of the figure."""
    axes.grid(color=GRID, linewidth=0.8)
    axes.set_axisbelow(True)
    for side in ("top", "right", "left"):
        axes.spines[side].set_visible(False)
    axes.spines["bottom"].set_color(AXIS)
    axes.tick_params(colors=MUTED, length=0)


def _time_panel(axes, series, colors, unit_label):
    """Run time by nprocs on a logarithmic axis with values at both ends."""
    low = min(min(s["time"]) for s in series)
    high = max(max(s["time"]) for s in series)
    bottom, top = low / 2.2, high * 1.8
    gap = 0.075 * math.log10(top / bottom)
    starts = _spread([math.log10(s["time"][0]) for s in series], gap)
    ends = _spread([math.log10(s["time"][-1]) for s in series], gap)
    halo = [_halo()]
    for one, color, start, end in zip(series, colors, starts, ends, strict=True):
        nprocs, walls = one["nprocs"], one["walls"]
        axes.fill_between(
            nprocs,
            [min(w) for w in walls],
            [max(w) for w in walls],
            color=color,
            alpha=0.25,
            linewidth=0,
        )
        axes.plot(
            nprocs,
            one["time"],
            color=color,
            linewidth=2.2,
            solid_capstyle="round",
            marker="o",
            markersize=4,
            markeredgecolor=BACKGROUND,
            markeredgewidth=0.8,
            zorder=3,
            clip_on=False,
        )
        axes.annotate(
            _format_seconds(one["time"][0]),
            (nprocs[0], 10**start),
            (7, 0),
            textcoords="offset points",
            color=INK,
            fontsize=FONT_SIZE - 1,
            fontweight="bold",
            va="center",
            path_effects=halo,
            zorder=5,
        )
        axes.annotate(
            _format_seconds(one["time"][-1]),
            (nprocs[-1], 10**end),
            (6, 0),
            textcoords="offset points",
            color=INK,
            fontsize=FONT_SIZE - 1,
            fontweight="bold",
            va="center",
            annotation_clip=False,
        )
        _name_line(axes, one, [s for s in series if s is not one], halo)
    axes.set_yscale("log")
    axes.set_ylim(bottom, top)
    decades = [10**power for power in range(-3, 5)]
    ticks = [t for t in decades if bottom <= t <= top]
    if len(ticks) < 3:
        ticks = [
            t for decade in decades for t in (decade, 3 * decade) if bottom <= t <= top
        ]
    axes.set_yticks(ticks)
    axes.set_yticklabels([f"{t:g} s" for t in ticks])
    axes.minorticks_off()
    last = max(s["nprocs"][-1] for s in series)
    axes.set(xlim=(1, last), xticks=_nice_ticks(last))
    axes.set_xlabel(unit_label, color=MUTED)
    axes.set_title("Run time (log)", loc="left", color=INK, fontweight="bold")
    _style_axes(axes)


def _name_line(axes, one, others, halo):
    """Name a line of the time panel at a place where other lines are not close.

    The name is left out when there is no such place or with more than three
    lines. The speedup panel names every line.
    """
    nprocs, times = one["nprocs"], one["time"]
    if len(others) > 2:
        return

    def other_time(other, i):
        """Time of the other line at the measured nprocs nearest to *i*."""
        j = min(
            range(len(other["nprocs"])),
            key=lambda j: abs(other["nprocs"][j] - nprocs[i]),
        )
        return other["time"][j]

    def distance(other, i):
        return abs(math.log10(other_time(other, i) / times[i]))

    def room(i):
        return min((distance(other, i) for other in others), default=1)

    at = min(range(len(nprocs)), key=lambda i: abs(nprocs[i] - nprocs[-1] / 2))
    away = [i for i in range(1, len(nprocs) - 1) if nprocs[i] >= nprocs[-1] * 0.2]
    if room(at) < 0.1 and away:
        at = max(away, key=room)
    if room(at) < 0.08:
        return
    nearest = min(others, key=lambda other: distance(other, at), default=None)
    above = (
        nearest is not None and other_time(nearest, at) < times[at] and room(at) < 0.25
    )
    axes.annotate(
        one["label"],
        (nprocs[at], times[at]),
        (0, 7 if above else -11),
        textcoords="offset points",
        color=MUTED,
        fontsize=FONT_SIZE - 1.5,
        ha="center",
        path_effects=halo,
        zorder=5,
    )


def _speedup_panel(axes, series, colors, unit_label, unit):
    """Speedup by nprocs with an ideal line, values and names at the ends."""
    last = max(s["nprocs"][-1] for s in series)
    best = max(
        statistics.median(s["walls"][0]) / min(w) for s in series for w in s["walls"]
    )
    # Cut the axis when the best speedup is far below the highest nprocs.
    top = last if best * 1.5 >= last else max(4, math.ceil(best * 1.35))
    bottom = 1 - 0.4 * top / 16
    axes.plot(
        [1, last], [1, last], color=AXIS, linewidth=1, linestyle=(0, (4, 3)), zorder=1
    )
    ends = []
    for one, color in zip(series, colors, strict=True):
        nprocs, walls = one["nprocs"], one["walls"]
        speedup = [one["time"][0] / t for t in one["time"]]
        # The range of the runs relative to the median run with the fewest
        # nprocs, so that one slow first run does not widen the band.
        base = statistics.median(walls[0])
        axes.fill_between(
            nprocs,
            [1] + [base / max(w) for w in walls[1:]],
            [1] + [base / min(w) for w in walls[1:]],
            color=color,
            alpha=0.25,
            linewidth=0,
        )
        axes.plot(
            nprocs,
            speedup,
            color=color,
            linewidth=2.2,
            solid_capstyle="round",
            marker="o",
            markersize=4,
            markeredgecolor=BACKGROUND,
            markeredgewidth=0.8,
            zorder=3,
            clip_on=False,
        )
        ends.append((nprocs[-1], speedup[-1]))
    # With more than three lines, value and name share one line.
    one_line = len(series) > 3
    gap = top * (0.075 if one_line else 0.13)
    places = _spread([end for _, end in ends], gap)
    # Keep the lowest label above the axis, pushing up only as far as needed.
    floor = 1 + gap * 0.35
    previous = None
    for i in sorted(range(len(places)), key=places.__getitem__):
        lowest = floor if previous is None else previous + gap
        places[i] = max(places[i], lowest)
        previous = places[i]
    # Keep the highest label in the panel too, pushing down only as needed.
    ceiling = top * 1.02 - gap * 0.35
    previous = None
    for i in sorted(range(len(places)), key=places.__getitem__, reverse=True):
        highest = ceiling if previous is None else previous - gap
        places[i] = min(places[i], highest)
        previous = places[i]
    for place, (end_nprocs, end), one, color in zip(
        places, ends, series, colors, strict=True
    ):
        axes.plot(
            [end_nprocs + last * 0.015, last * 1.045],
            [end, place],
            color=color,
            linewidth=0.8,
            clip_on=False,
        )
        x = last * 1.055
        axes.text(
            x,
            place if one_line else place + top * 0.022,
            _format_speedup(end),
            color=INK,
            fontsize=FONT_SIZE,
            fontweight="bold",
            va="center",
            clip_on=False,
        )
        if one_line:
            axes.annotate(
                one["short"],
                (x, place),
                (32 if max(end for _, end in ends) >= 10 else 27, 0),
                textcoords="offset points",
                color=MUTED,
                fontsize=FONT_SIZE - 2,
                va="center",
                annotation_clip=False,
            )
        else:
            axes.text(
                x,
                place - top * 0.035,
                one["label"],
                color=MUTED,
                fontsize=FONT_SIZE - 2,
                va="center",
                clip_on=False,
            )
    if top == last:
        ticks = _nice_ticks(top)
    else:
        step = next(s for s in (1, 2, 4, 5, 10, 20, 25, 50, 100, 200) if top / s <= 5)
        ticks = (
            [1, *range(step, top + 1, step)] if step > 1 else list(range(1, top + 1))
        )
    axes.set(
        xlim=(1, last),
        ylim=(bottom, top * 1.02),
        xticks=_nice_ticks(last),
        yticks=ticks,
    )
    axes.set_yticklabels([f"{t}{MULTIPLICATION_SIGN}" for t in ticks])
    if top * 4 >= last:
        # Along the line, rotated with it as it is drawn.
        axes.text(
            top * 0.52,
            top * 0.575,
            "ideal",
            color=MUTED,
            fontsize=FONT_SIZE - 1,
            rotation=45,
            rotation_mode="anchor",
            transform_rotates_text=True,
        )
    else:
        # The line is steep and short, so the label goes where it leaves.
        axes.annotate(
            "ideal",
            (top, top * 1.02),
            (4, -8),
            textcoords="offset points",
            color=MUTED,
            fontsize=FONT_SIZE - 1,
        )
    axes.set_xlabel(unit_label, color=MUTED)
    axes.set_title(f"Speedup over one {unit}", loc="left", color=INK, fontweight="bold")
    _style_axes(axes)


def _memory_panel(axes, series, colors, data_label):
    """Peak memory with the size of the data as bars on a logarithmic axis.

    Without data sizes, only the memory bars are drawn.
    """
    memory = [s["memory"] for s in series]
    data = [s["data"] for s in series]
    with_data = all(data)
    values = memory + (data if with_data else [])
    low = min(values) / 3
    positions = list(range(len(series)))
    width = 0.36 if with_data else 0.62
    offset = 0.19 if with_data else 0
    for position, used, color in zip(positions, memory, colors, strict=True):
        axes.bar(position + offset, used - low, bottom=low, width=width, color=color)
        axes.text(
            position + offset,
            used * 1.12,
            _format_memory(used).replace(" ", "\n"),
            ha="center",
            va="bottom",
            color=INK,
            fontsize=FONT_SIZE - 3,
            fontweight="bold",
            linespacing=1.0,
        )
    if with_data:
        for position, size, used in zip(positions, data, memory, strict=True):
            axes.bar(position - offset, size - low, bottom=low, width=width, color=DATA)
            # Inside the gray bar when the memory bar has a similar height,
            # so that the two labels do not touch.
            inside = 0.6 < used / size < 1.8
            axes.text(
                position - offset,
                size / 1.25 if inside else size * 1.12,
                _format_memory(size).replace(" ", "\n"),
                ha="center",
                va="top" if inside else "bottom",
                color=MUTED,
                fontsize=FONT_SIZE - 3,
                linespacing=1.0,
            )
        axes.text(
            0.02,
            -0.115,
            "■",
            color=DATA,
            transform=axes.transAxes,
            fontsize=FONT_SIZE + 1,
            va="top",
        )
        axes.text(
            0.17,
            -0.12,
            data_label,
            color=MUTED,
            transform=axes.transAxes,
            fontsize=FONT_SIZE - 2,
            va="top",
        )
    axes.set_yscale("log")
    axes.set(
        xlim=(-0.6, max(len(series), 2) - 0.4),
        ylim=(low, max(values) * 4),
        yticks=[],
    )
    axes.minorticks_off()
    axes.set_xticks(positions)
    labels = [s["short"] for s in series]
    tilt = len(labels) > 4 or max(len(label) for label in labels) > 5
    axes.set_xticklabels(
        labels,
        fontsize=FONT_SIZE - (3 if tilt else 2),
        rotation=40 if tilt else 0,
        ha="right" if tilt else "center",
        rotation_mode="anchor",
    )
    title = "Memory and data (log)" if with_data else "Peak memory (log)"
    axes.set_title(title, loc="left", color=INK, fontweight="bold")
    _style_axes(axes)
    axes.grid(visible=False)


def _halo():
    """Outline in the background color which keeps labels readable over lines."""
    import matplotlib.patheffects as pe  # pylint: disable=import-outside-toplevel

    return pe.withStroke(linewidth=2.5, foreground=BACKGROUND)


def nprocs_overview_plot(
    results,
    filename=None,
    unit="thread",
    data_label="data size",
    figsize=(7.2, 3.9),
    dpi=150,
):
    """Plot run time, speedup, and peak memory of nprocs benchmarks side by side.

    This is the figure of the Performance sections of tool manuals.
    Each result is one line, drawn in a color from light to dark in the order
    of *results*, so the results are typically ordered from the smallest to
    the largest data. Each result needs the attributes *nprocs*, *all_times*,
    and *label*, as returned by :func:`~grass.benchmark.benchmark_nprocs`.
    The lines show the median of the runs and a band shows their range.

    The third panel shows the highest peak memory of each result, which needs
    the *all_max_memory* attribute. A result can also have a *data_size*
    attribute, the size of the data in MiB (for rasters, typically the number
    of cells of all inputs and outputs times the bytes per cell), which is
    then drawn as a gray bar next to the memory, with *data_label* as its
    legend. Without memory, the figure has only the time and speedup panels.
    The optional *short_label* attribute is used under the bars instead of
    *label*. These attributes are set on the results, so that they are saved
    and loaded with them (see :func:`~grass.benchmark.save_results_to_file`).
    All results need the same nprocs values, starting with 1.

    *unit* is what nprocs counts, "thread" or "process". The figure has the
    background color of the manual pages and no title, because the title goes
    into the caption of the figure. *figsize* (width and height in inches) and
    *dpi* are passed to matplotlib. When *filename* is not provided, the
    figure is shown.
    """
    if not results:
        msg = "No results to plot"
        raise ValueError(msg)
    if unit not in UNIT_LABELS:
        msg = f"Unit needs to be one of {', '.join(UNIT_LABELS)}, not '{unit}'"
        raise ValueError(msg)
    series = [_series_from_result(result) for result in results]
    nprocs = series[0]["nprocs"]
    if nprocs[0] != 1 or any(one["nprocs"] != nprocs for one in series):
        msg = "All results need the same nprocs values, starting with 1"
        raise ValueError(msg)
    plt = get_pyplot(to_file=bool(filename))
    with_memory = all(s["memory"] is not None for s in series)
    colors = _series_colors(len(series))
    unit_label = UNIT_LABELS[unit]
    with plt.rc_context(
        {
            "figure.facecolor": BACKGROUND,
            "axes.facecolor": BACKGROUND,
            "savefig.facecolor": BACKGROUND,
            "font.size": FONT_SIZE,
            "axes.titlesize": FONT_SIZE,
            "axes.titlepad": 9,
        }
    ):
        if with_memory:
            figure, (time_axes, speedup_axes, memory_axes) = plt.subplots(
                1,
                3,
                figsize=figsize,
                dpi=dpi,
                gridspec_kw={"width_ratios": [1, 1, 1.25 if len(series) > 3 else 0.9]},
            )
        else:
            figure, (time_axes, speedup_axes) = plt.subplots(
                1, 2, figsize=figsize, dpi=dpi
            )
        figure.subplots_adjust(
            left=0.105, right=0.975, top=0.95, bottom=0.14, wspace=0.62
        )
        _time_panel(time_axes, series, colors, unit_label)
        _speedup_panel(speedup_axes, series, colors, unit_label, unit)
        if with_memory:
            _memory_panel(memory_axes, series, colors, data_label)
        if filename:
            figure.savefig(filename, bbox_inches="tight", pad_inches=0.1)
            plt.close(figure)
        else:
            plt.show()
