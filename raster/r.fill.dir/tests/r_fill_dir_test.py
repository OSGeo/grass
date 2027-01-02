# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Check filling and eight-connected unresolved-area numbering."""

import math
import os
from io import StringIO

import pytest

import grass.script as gs
from grass.tools import Tools


@pytest.fixture
def session(tmp_path):
    project = tmp_path / "xy"
    gs.create_project(project)
    with gs.setup.init(project, env=os.environ.copy()) as active:
        yield active


def parse_ascii(text, rows, cols):
    lines = text.splitlines()
    assert len(lines) == rows + 6
    header = [line.split(":", 1) for line in lines[:6]]
    assert all(len(pair) == 2 for pair in header)
    values = {key.strip(): value.strip() for key, value in header}
    assert set(values) == {"north", "south", "east", "west", "rows", "cols"}
    assert int(values["rows"]) == rows
    assert int(values["cols"]) == cols
    assert [float(values[key]) for key in ("north", "south", "east", "west")] == [
        rows,
        0,
        cols,
        0,
    ]
    grid = []
    for line in lines[6:]:
        fields = line.split()
        assert len(fields) == cols
        row = [None if field == "*" else float(field) for field in fields]
        assert all(value is None or math.isfinite(value) for value in row)
        grid.append(row)
    return grid


def run_dem(session, grid, mode):
    rows, cols = len(grid), len(grid[0])
    assert all(len(row) == cols for row in grid)
    text = (
        f"north: {rows}\nsouth: 0\neast: {cols}\nwest: 0\nrows: {rows}\ncols: {cols}\n"
    )
    text += "\n".join(
        " ".join("*" if value is None else str(value) for value in row) for row in grid
    )
    with Tools(session=session) as tools:
        tools.r_in_ascii(input=StringIO(text + "\n"), output="dem", type="CELL")
        tools.g_region(raster="dem")
        tools.r_fill_dir(
            input="dem",
            output="filled",
            direction="direction",
            areas="areas",
            flags=mode,
        )
        return {
            name: parse_ascii(
                tools.r_out_ascii(input=name, precision=17, null_value="*").text,
                rows,
                cols,
            )
            for name in ("filled", "direction", "areas")
        }


@pytest.mark.parametrize("shape", ["diagonal", "separate", "connected"])
def test_exact_component_ids(session, shape):
    if shape == "diagonal":
        rows, cols = 6, 6
        components = [{(2, 2), (3, 3)}]
    elif shape == "separate":
        rows, cols = 9, 13
        components = [
            {(r, c) for r in range(a, a + 2) for c in range(b, b + 2)}
            for a, b in ((2, 2), (5, 9))
        ]
    else:
        rows, cols = 17, 17
        components = [{(r, c) for r in range(2, 15) for c in range(2, 15)}]
    labels = {
        coordinate: number
        for number, component in enumerate(components, 1)
        for coordinate in component
    }
    grid = [[0 if (r, c) in labels else 10 for c in range(cols)] for r in range(rows)]
    result = run_dem(session, grid, "f")
    assert result["filled"] == grid
    assert result["areas"] == [
        [labels.get((r, c), -1) for c in range(cols)] for r in range(rows)
    ]


@pytest.mark.parametrize("mode", ["f", ""])
def test_empty_open_flat(session, mode):
    grid = [[10] * 9 for _ in range(9)]
    result = run_dem(session, grid, mode)
    assert result["filled"] == grid
    assert all(value is not None for row in result["direction"] for value in row)
    # Empty problem-area values require a separate, agreed output contract.


@pytest.mark.parametrize("mode", ["f", ""])
def test_null_outlet(session, mode):
    grid = [
        [0 if 2 <= r <= 4 and 2 <= c <= 4 else 10 for c in range(7)] for r in range(7)
    ]
    grid[1][3] = None
    result = run_dem(session, grid, mode)
    assert result["filled"] == grid
    assert result["direction"][1][3] is None


def test_normal_fills_depression(session):
    grid = [
        [0 if 2 <= r <= 4 and 2 <= c <= 4 else 10 for c in range(7)] for r in range(7)
    ]
    result = run_dem(session, grid, "")
    assert result["filled"] == [[10] * 7 for _ in range(7)]
