# SPDX-FileCopyrightText: 2026 Vaclav Petras
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of the overview figure of nprocs benchmarks in grass.benchmark"""

from types import SimpleNamespace

import pytest

from grass.benchmark import nprocs_overview_plot
from grass.benchmark.overview import (
    MULTIPLICATION_SIGN,
    _format_memory,
    _format_seconds,
    _format_speedup,
    _nice_ticks,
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


def test_series_colors_are_fixed_up_to_five_and_spaced_beyond():
    pytest.importorskip("matplotlib")
    assert _series_colors(3) == ["#4cb05b", "#088b36", "#00393f"]
    colors = _series_colors(7)
    assert len(colors) == len(set(colors)) == 7
    assert colors[0] == "#4cb05b"
    assert colors[-1] == "#002024"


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


def test_line_names_touch_nothing():
    """Names of lines stay inside the time panel and apart from other texts"""
    plt = pytest.importorskip("matplotlib.pyplot")
    from grass.benchmark import overview

    for count in range(2, 8):
        nprocs = [2**i for i in range(count)]
        results = [
            make_result("weighted average", 10, nprocs=nprocs),
            make_result("median", 20, nprocs=nprocs),
            make_result("1 operation", 5, nprocs=nprocs),
        ]
        series = [overview._series_from_result(result) for result in results]
        figure, axes = plt.subplots(figsize=(2.4, 3.9))
        overview._time_panel(axes, series, overview._series_colors(3), "Threads")
        panel = axes.get_window_extent()
        names = [t for t in axes.texts if t.get_text() in {s["label"] for s in series}]
        assert names, count
        for name in names:
            box = name.get_window_extent()
            assert panel.x0 <= box.x0, (count, name.get_text())
            assert box.x1 <= panel.x1, (count, name.get_text())
            for other in axes.texts:
                if other is not name:
                    assert not box.overlaps(other.get_window_extent()), (
                        count,
                        name.get_text(),
                        other.get_text(),
                    )
        plt.close(figure)
