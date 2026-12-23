# SPDX-FileCopyrightText: 2026 Vaclav Petras
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of the overview figure of nprocs benchmarks in grass.benchmark"""

import itertools
from types import SimpleNamespace

import pytest

from grass.benchmark import nprocs_overview_plot
from grass.benchmark.overview import (
    MULTIPLICATION_SIGN,
    SERIES_COLORS,
    SERIES_RAMP,
    _format_memory,
    _format_seconds,
    _format_speedup,
    _hex_to_oklab,
    _nice_ticks,
    _ramp_colors,
    _series_colors,
    _spread,
)


def make_result(
    label, scale, memory=True, data_size=None, nprocs=(1, 2, 4, 8), scaling=True
):
    nprocs = list(nprocs)
    times = [scale / n if scaling else scale for n in nprocs]
    all_times = [[t, t * 1.1, t * 0.95] for t in times]
    result = SimpleNamespace(nprocs=nprocs, all_times=all_times, label=label)
    if memory:
        result.all_max_memory = [[100.0 * scale] * 3 for _ in nprocs]
    if data_size is not None:
        result.data_size = data_size
    return result


@pytest.mark.parametrize(
    ("top", "ticks"),
    [
        (8, [1, 2, 4, 6, 8]),
        (12, [1, 4, 8, 12]),
        (64, [1, 16, 32, 48, 64]),
        (3, [1, 2, 3]),
        (18, [1, 4, 8, 12, 16, 18]),
    ],
)
def test_nice_ticks(top, ticks):
    assert _nice_ticks(top) == ticks


def test_spread_keeps_order_and_gap():
    placed = _spread([1.0, 1.05, 3.0], 0.5)
    assert placed[0] < placed[1] < placed[2]
    assert placed[1] - placed[0] == pytest.approx(0.5)
    assert sum(placed) == pytest.approx(5.05)


def test_series_colors_are_fixed_up_to_six_and_computed_beyond():
    assert _series_colors(3) == ["#6ed079", "#078738", "#00393f"]
    colors = _series_colors(7)
    assert len(colors) == len(set(colors)) == 7
    assert colors[0] == SERIES_RAMP[0]
    assert colors[-1] == SERIES_RAMP[-1]
    steps = [
        _hex_to_oklab(a)[0] - _hex_to_oklab(b)[0] for a, b in itertools.pairwise(colors)
    ]
    # Rounding to 8 bits per channel moves the lightness by less than 0.005.
    assert max(steps) - min(steps) < 0.01


@pytest.mark.parametrize("count", [2, 3, 4, 5, 6])
def test_series_colors_follow_the_rule(count):
    for fixed, computed in zip(SERIES_COLORS[count], _ramp_colors(count), strict=True):
        for i in (1, 3, 5):
            assert abs(int(fixed[i : i + 2], 16) - int(computed[i : i + 2], 16)) <= 1


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (155.2, "155 s"),
        (9.96, "10 s"),
        (4.84, "4.8 s"),
        (0.996, "1.0 s"),
        (0.52, "0.52 s"),
        (0.0123, "0.012 s"),
    ],
)
def test_format_seconds(value, text):
    assert _format_seconds(value) == text


def test_format_memory_and_speedup():
    assert _format_memory(300) == "315 MB"
    assert _format_memory(953.6) == "1.0 GB"
    assert _format_memory(4400) == "4.6 GB"
    assert _format_speedup(3.44) == f"3.4{MULTIPLICATION_SIGN}"
    assert _format_speedup(31.6) == f"32{MULTIPLICATION_SIGN}"


@pytest.mark.parametrize(
    "results",
    [
        [
            make_result("1M cells", 10, data_size=50),
            make_result("4M cells", 40, data_size=200),
        ],
        [make_result("small", 10), make_result("large", 40)],
        [make_result("no memory", 10, memory=False)],
        [make_result("no data", 10, data_size=0)],
        [make_result(f"{i}M cells", 10 * i) for i in range(1, 8)],
        [make_result("flat", 10, nprocs=(1, 2, 4, 8, 16, 32, 64), scaling=False)],
        [make_result("short runs", 0.02)],
        [
            make_result("weighted average", 10, data_size=50, nprocs=(1, 2)),
            make_result("median", 20, data_size=50, nprocs=(1, 2)),
        ],
    ],
)
def test_plot_is_written(tmp_path, results):
    pytest.importorskip("matplotlib")
    filename = tmp_path / "overview.png"
    nprocs_overview_plot(results, filename=str(filename), dpi=50)
    assert filename.stat().st_size > 0


@pytest.mark.parametrize(
    ("results", "unit"),
    [
        ([], "thread"),
        ([make_result("from 2", 10, nprocs=(2, 4, 8))], "thread"),
        ([make_result("a", 10), make_result("b", 10, nprocs=(1, 2))], "thread"),
        ([make_result("a", 10)], "core"),
    ],
)
def test_invalid_input(tmp_path, results, unit):
    with pytest.raises(ValueError, match=r"results|nprocs|Unit"):
        nprocs_overview_plot(results, filename=str(tmp_path / "x.png"), unit=unit)


def placed_names(series):
    """Draw the time panel and check the names placed in it.

    Each name stays inside the panel, overlaps no other text, and no line
    crosses it. Returns the names as a dictionary of label to text.
    """
    plt = pytest.importorskip("matplotlib.pyplot")
    from grass.benchmark import overview

    figure, axes = plt.subplots(figsize=(2.4, 3.9))
    overview._time_panel(axes, series, overview._series_colors(len(series)), "Threads")
    panel = axes.get_window_extent()
    labels = {one["label"] for one in series}
    names = {t.get_text(): t for t in axes.texts if t.get_text() in labels}
    to_data = axes.transData.inverted().transform
    for label, name in names.items():
        box = name.get_window_extent()
        assert panel.x0 <= box.x0, label
        assert box.x1 <= panel.x1, label
        for other in axes.texts:
            if other is not name:
                assert not box.overlaps(other.get_window_extent()), (
                    label,
                    other.get_text(),
                )
        left, right = to_data((box.x0, 0))[0], to_data((box.x1, 0))[0]
        for one in series:
            for step in range(41):
                x = left + (right - left) * step / 40
                y = axes.transData.transform((x, overview._line_time(one, x)))[1]
                assert not box.y0 < y < box.y1, (label, one["label"], x)
    plt.close(figure)
    return names


@pytest.mark.parametrize("count", range(2, 8))
def test_line_names_touch_nothing(count):
    """Names of lines stay inside the time panel, apart from texts and lines"""
    from grass.benchmark import overview

    nprocs = [2**i for i in range(count)]
    results = [
        make_result("weighted average", 10, nprocs=nprocs),
        make_result("median", 20, nprocs=nprocs),
        make_result("1 operation", 5, nprocs=nprocs),
    ]
    names = placed_names([overview._series_from_result(r) for r in results])
    assert names


def test_line_name_moves_off_a_blocked_segment():
    """A name leaves the last segment when lines run just above and below it"""
    from grass.benchmark import overview

    nprocs = [1, 2, 4, 8, 16, 32]
    times = [100 / n for n in nprocs]
    # Far from the first line up to 8 threads and close on both sides from
    # 16 on, so that both places for its name on the last segment are crossed.
    above = [300 / n for n in nprocs[:4]] + [t * 1.25 for t in times[4:]]
    below = [30 / n for n in nprocs[:4]] + [t / 1.25 for t in times[4:]]
    results = [
        SimpleNamespace(
            nprocs=nprocs, label=label, all_times=[[t, t, t] for t in values]
        )
        for label, values in (("first", times), ("above", above), ("below", below))
    ]
    names = placed_names([overview._series_from_result(r) for r in results])
    if "first" in names:
        assert names["first"].xy[0] < 16
