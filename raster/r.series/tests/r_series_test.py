# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test r.series aggregation with map and file input, weights, and nprocs

The reference files in the data directory come from the former shell test.
They are the expected r.out.ascii output for the maps named in the file name.

The input maps are constants (100 to 600), so that the results are the same
in every cell. The former shell test also had reference files for the weighted
results, but they do not match what r.series computes (weighted average,
weighted sum and weighted count), so the expected weighted values are computed
here instead.
"""

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

import grass.script as gs
from grass.tools import Tools

DATA_DIR = Path(__file__).parent / "data"

MAPS = [f"prec_{i}" for i in range(1, 7)]
VALUES = [100, 200, 300, 400, 500, 600]
WEIGHTS = [6, 3, 2, 1.5, 1.2, 1]
# Weights in the weighted file; prec_3 has none, so the default of 1 applies.
FILE_WEIGHTS = [3, 1.5, 1, 0.75, 0.6, 0.5]

# The files have empty lines, which r.series skips.
FILE_CONTENT = "prec_1\n\nprec_2\nprec_3\n\nprec_4\n\nprec_5\n\n\nprec_6\n\n\n"
FILE_WEIGHTS_CONTENT = (
    "prec_1|3\n\nprec_2|1.5\nprec_3\n\nprec_4|0.75\n\nprec_5|0.6\n\n\nprec_6|0.5\n\n\n"
)

# Method and the name used for it in the reference files
METHODS = [
    ("average", "mean"),
    ("maximum", "max"),
    ("minimum", "min"),
    ("count", "count"),
    ("range", "range"),
    ("sum", "sum"),
]


@pytest.fixture(scope="module")
def series(tmp_path_factory):
    """Tools with constant input maps and the input files (scope: module)"""
    tmp_path = tmp_path_factory.mktemp("r_series")
    project = tmp_path / "xy_test"
    gs.create_project(project)
    file = tmp_path / "maps.txt"
    file.write_text(FILE_CONTENT)
    file_weights = tmp_path / "maps_weights.txt"
    file_weights.write_text(FILE_WEIGHTS_CONTENT)
    with (
        gs.setup.init(project, env=os.environ.copy()) as session,
        Tools(session=session) as tools,
    ):
        tools.g_region(s=0, n=80, w=0, e=120, b=0, t=50, res=10, res3=10, flags="3")
        for name, value in zip(MAPS, VALUES, strict=True):
            tools.r_mapcalc(expression=f"{name} = {value}")
        yield SimpleNamespace(tools=tools, file=file, file_weights=file_weights)


def reference(name):
    return (DATA_DIR / f"{name}.ref").read_text()


def ascii_output(tools, name):
    return tools.r_out_ascii(input=name, precision=0).stdout


def run_series(series, method, nprocs, **inputs):
    """Run r.series into the map result, using -z for some of the methods"""
    series.tools.r_series(
        output="result",
        method=method,
        nprocs=nprocs,
        flags="" if method in ("maximum", "count", "sum") else "z",
        overwrite=True,
        **inputs,
    )


@pytest.mark.parametrize("nprocs", [1, 8])
@pytest.mark.parametrize("source", ["maps", "file"])
@pytest.mark.parametrize(("method", "ref_method"), METHODS)
def test_method_matches_reference(series, method, ref_method, source, nprocs):
    """Each method gives the reference result for map and file input"""
    if source == "maps":
        run_series(series, method, nprocs, input=MAPS)
    else:
        run_series(series, method, nprocs, file=series.file)
    number = 1 if source == "maps" else 2
    assert ascii_output(series.tools, "result") == reference(
        f"test_{number}_prec_{ref_method}"
    )


@pytest.mark.parametrize("nprocs", [1, 8])
@pytest.mark.parametrize("source", ["weights_option", "file"])
@pytest.mark.parametrize("method", [method for method, _ in METHODS])
def test_weighted_methods(series, method, source, nprocs):
    """Weights apply to average, sum and count; other methods ignore them"""
    if source == "weights_option":
        weights = WEIGHTS
        run_series(series, method, nprocs, input=MAPS, weights=WEIGHTS)
    else:
        weights = FILE_WEIGHTS
        run_series(series, method, nprocs, file=series.file_weights)
    weighted_sum = sum(w * v for w, v in zip(weights, VALUES, strict=True))
    expected = {
        "average": weighted_sum / sum(weights),
        "sum": weighted_sum,
        "count": sum(weights),
        "maximum": max(VALUES),
        "minimum": min(VALUES),
        "range": max(VALUES) - min(VALUES),
    }[method]
    stats = series.tools.r_univar(map="result", format="json")
    assert stats["min"] == stats["max"]
    assert stats["min"] == pytest.approx(expected, abs=1e-3)


@pytest.mark.parametrize("nprocs", [1, 8])
@pytest.mark.parametrize("source", ["maps", "file"])
def test_multiple_methods_and_outputs(series, source, nprocs):
    """Several methods can be computed at once into several outputs"""
    if source == "maps":
        inputs = {"input": MAPS, "flags": ""}
        number = 3
    else:
        inputs = {"file": series.file, "flags": "z"}
        number = 4
    outputs = [f"test_{number}_prec_{name}" for name in ("mean", "max", "min")]
    series.tools.r_series(
        output=outputs,
        method=["average", "maximum", "minimum"],
        nprocs=nprocs,
        overwrite=True,
        **inputs,
    )
    for output in outputs:
        assert ascii_output(series.tools, output) == reference(output)
