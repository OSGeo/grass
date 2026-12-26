# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test r3.neighbors

The reference files in the data directory come from the former shell test.
Each holds the expected r3.out.ascii output for the result of the neighborhood
method named in the file, test_neighbor_<input>_<method>.ref.
"""

import os
from pathlib import Path

import pytest

import grass.script as gs
from grass.tools import Tools

DATA_DIR = Path(__file__).parent / "data"

# Input map, method
CASES = [
    ("float", "average"),
    ("float", "sum"),
    ("double", "average"),
    ("double", "sum"),
    ("null", "sum"),
]


@pytest.fixture(scope="module")
def neighbor_session(tmp_path_factory):
    """Session with float, double and null 3D rasters (scope: module)"""
    project = tmp_path_factory.mktemp("r3_neighbors") / "xy_test"
    gs.create_project(project)
    with (
        gs.setup.init(project, env=os.environ.copy()) as session,
        Tools(session=session) as tools,
    ):
        tools.g_region(w=0, e=30, s=0, n=30, b=0, t=30, res3=10)
        tools.r3_mapcalc(expression="test_neighbor_float = float(3)")
        tools.r3_mapcalc(expression="test_neighbor_double = double(3)")
        tools.r3_mapcalc(expression="test_neighbor_null = null()")
        yield session


@pytest.mark.parametrize(("map_type", "method"), CASES)
def test_neighbors_matches_reference(neighbor_session, map_type, method):
    """The r3.neighbors result matches the reference file"""
    tools = Tools(session=neighbor_session)
    name = f"test_neighbor_{map_type}_{method}"
    tools.r3_neighbors(
        input=f"test_neighbor_{map_type}",
        output=name,
        method=method,
        window=[3, 3, 3],
    )
    data = tools.r3_out_ascii(input=name, precision=2).stdout
    assert data == (DATA_DIR / f"{name}.ref").read_text()
