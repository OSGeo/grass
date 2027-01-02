# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test r.series.accumulate methods, limits, range and basemap

The cases follow the former shell test, which used random input maps and
reference files that could not be reproduced (the random seed was not fixed).
Here the input maps are fixed arrays and the expected results are computed
with numpy from the formulas of the tool: the average of the inputs, capped at
the upper limit for BEDD, minus the lower limit, not below zero, plus the
basemap.
"""

import os
from io import StringIO

import numpy as np
import pytest

import grass.script as gs
from grass.tools import Tools

SHAPE = (8, 12)
INDEX = np.arange(SHAPE[0] * SHAPE[1])
# One row of the basemap is null, so that null stays null in the output.
BASEMAP = np.full(SHAPE, 10.0)
BASEMAP[2, :] = np.nan
# Values in the ranges 0-15, 1-14, and 2-13 as in the former shell test
MAPS = {
    "map_a": (INDEX * 7 % 16).reshape(SHAPE),
    "map_b": (INDEX * 5 % 14 + 1).reshape(SHAPE),
    "map_c": (INDEX * 3 % 12 + 2).reshape(SHAPE),
    "basemap": BASEMAP,
    "lower": np.full(SHAPE, 5.0),
    "upper": np.full(SHAPE, 10.0),
}
THREE = ["map_a", "map_b", "map_c"]


def write_map(tools, name, array):
    """Import the array as a floating point raster map, nan being null"""
    rows = "\n".join(" ".join("*" if np.isnan(v) else str(v) for v in r) for r in array)
    header = (
        f"north: 80\nsouth: 0\neast: 120\nwest: 0\nrows: {SHAPE[0]}\ncols: {SHAPE[1]}\n"
    )
    tools.r_in_ascii(input=StringIO(header + rows), output=name, type="DCELL")


def read_map(tools, name):
    """Read the map as an array, with nan for null"""
    text = tools.r_out_ascii(input=name, precision=6).stdout
    rows = [line.split() for line in text.splitlines()[6:]]
    return np.array([[np.nan if v == "*" else float(v) for v in r] for r in rows])


def expected_result(names, method, lower=None, upper=None, value_range=None):
    """Expected accumulation, one cell at a time"""
    result = np.empty(SHAPE)
    for cell in np.ndindex(SHAPE):
        values = [MAPS[name][cell] for name in names]
        if value_range:
            values = [v for v in values if value_range[0] <= v <= value_range[1]]
        if not values:
            result[cell] = BASEMAP[cell]
            continue
        average = sum(values) / len(values)
        if method == "mean":
            value = average
        else:
            if method == "huglin":
                average = (average + max(values)) / 2
            elif method == "bedd":
                average = min(average, upper)
            value = max(average - lower, 0)
        result[cell] = value + BASEMAP[cell]
    return result


@pytest.fixture(scope="module")
def accumulate_tools(tmp_path_factory):
    """Tools in a project with the input maps from the arrays (scope: module)"""
    project = tmp_path_factory.mktemp("r_series_accumulate") / "xy_test"
    gs.create_project(project)
    with (
        gs.setup.init(project, env=os.environ.copy()) as session,
        Tools(session=session) as tools,
    ):
        tools.g_region(s=0, n=80, w=0, e=120, res=10)
        for name, array in MAPS.items():
            write_map(tools, name, array)
        yield tools


# Input maps, method, tool options, and the limits used in the expected result
CASES = {
    "bedd_one_map_lower_map_limits": (
        ["map_a"],
        "bedd",
        {"lower": "lower", "limits": [5, 10]},
        {"lower": 5, "upper": 10},
    ),
    "gdd_one_map_lower_map": (
        ["map_a"],
        "gdd",
        {"lower": "lower"},
        {"lower": 5},
    ),
    "gdd_three_maps_limits": (
        THREE,
        "gdd",
        {"limits": [5, 10]},
        {"lower": 5},
    ),
    "bedd_three_maps_limits": (
        THREE,
        "bedd",
        {"limits": [5, 10]},
        {"lower": 5, "upper": 10},
    ),
    "bedd_three_maps_lower_map_limits": (
        THREE,
        "bedd",
        {"lower": "lower", "limits": [5, 10]},
        {"lower": 5, "upper": 10},
    ),
    "bedd_three_maps_lower_and_upper_maps": (
        THREE,
        "bedd",
        {"lower": "lower", "upper": "upper"},
        {"lower": 5, "upper": 10},
    ),
    "huglin_three_maps_limits": (
        THREE,
        "huglin",
        {"limits": [5, 10]},
        {"lower": 5},
    ),
}


@pytest.mark.parametrize(
    ("names", "method", "options", "limits"), CASES.values(), ids=CASES
)
def test_index_methods(accumulate_tools, names, method, options, limits):
    """Index methods match the formulas, with basemap and null in basemap"""
    accumulate_tools.r_series_accumulate(
        basemap="basemap",
        input=names,
        output="result",
        overwrite=True,
        method=method,
        flags="f",
        **options,
    )
    result = read_map(accumulate_tools, "result")
    expected = expected_result(names, method, **limits)
    # The output map is single precision (-f).
    np.testing.assert_allclose(result, expected, rtol=1e-6, atol=1e-6)


@pytest.mark.parametrize("names", [["map_a"], THREE], ids=["one_map", "three_maps"])
def test_mean_with_range(accumulate_tools, names):
    """Values outside the range are ignored and the basemap is added"""
    accumulate_tools.r_series_accumulate(
        basemap="basemap",
        input=names,
        output="result",
        overwrite=True,
        method="mean",
        range=[6, 9],
    )
    result = read_map(accumulate_tools, "result")
    expected = expected_result(names, "mean", value_range=(6, 9))
    np.testing.assert_allclose(result, expected, atol=1e-6)


def test_mean(accumulate_tools):
    """Mean of the maps plus the basemap"""
    accumulate_tools.r_series_accumulate(
        basemap="basemap",
        input=THREE,
        output="result",
        overwrite=True,
        method="mean",
    )
    result = read_map(accumulate_tools, "result")
    np.testing.assert_allclose(result, expected_result(THREE, "mean"), atol=1e-6)
