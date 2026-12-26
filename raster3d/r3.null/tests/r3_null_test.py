# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test r3.null

The reference files in the data directory come from the former shell test.
test_volume_<type>[_null]_<n>.ref is the expected r3.out.ascii output with
precision 3 after r3.null was run on a map built by the test.
"""

import os
from pathlib import Path

import pytest

import grass.script as gs
from grass.tools import Tools

DATA_DIR = Path(__file__).parent / "data"

# Reference name, map type, whether the map has nulls, and r3.null options
CASES = [
    ("float_1", "float", False, {"setnull": "3,4,5"}),
    ("float_2", "float", False, {"setnull": "7,8,9"}),
    ("float_null_1", "float", True, {"null": -1.5}),
    ("float_null_2", "float", True, {"null": -10.5}),
    ("double_1", "double", False, {"setnull": "3,4,5"}),
    ("double_2", "double", False, {"setnull": "7,8,9"}),
    ("double_null_1", "double", True, {"null": -1.5}),
    ("double_null_2", "double", True, {"null": -10.5}),
]


@pytest.fixture(scope="module")
def volume_session(tmp_path_factory):
    """Session with a small 3D region (scope: module)"""
    project = tmp_path_factory.mktemp("r3_null") / "xy_test"
    gs.create_project(project)
    with (
        gs.setup.init(project, env=os.environ.copy()) as session,
        Tools(session=session) as tools,
    ):
        tools.g_region(s=0, n=80, w=0, e=120, b=0, t=50, res=10, res3=10, flags="3")
        yield session


def make_volume(tools, name, kind, with_nulls):
    """Create a 3D raster with value col + row + depth, optionally with nulls"""
    expression = f"{kind}(col() + row() + depth())"
    if with_nulls:
        expression = f"if(row() == 1 || row() == 5, null(), {expression})"
    tools.r3_mapcalc(expression=f"{name} = {expression}")


def null_cells(tools, name):
    """Number of null cells of a 3D raster"""
    return int(tools.r3_univar(map=name, flags="g").keyval["null_cells"])


@pytest.mark.parametrize(("ref", "kind", "with_nulls", "options"), CASES)
def test_null_matches_reference(volume_session, ref, kind, with_nulls, options):
    """Setting or replacing nulls gives the reference output"""
    tools = Tools(session=volume_session)
    name = f"volume_{ref}"
    make_volume(tools, name, kind, with_nulls)
    tools.r3_null(map=name, **options)
    data = tools.r3_out_ascii(input=name, precision=3).stdout
    assert data == (DATA_DIR / f"test_volume_{ref}.ref").read_text()


@pytest.fixture(scope="module")
def multi_tile_session(tmp_path_factory):
    """Session with a region of several tiles (scope: module)

    The former ticket 2992 bug only showed with more than one tile, which
    the region of volume_session does not have.
    """
    project = tmp_path_factory.mktemp("r3_null_tiles") / "xy_test"
    gs.create_project(project)
    with (
        gs.setup.init(project, env=os.environ.copy()) as session,
        Tools(session=session) as tools,
    ):
        tools.g_region(
            n=220180,
            s=219900,
            w=638360,
            e=638720,
            t=153,
            b=106,
            res=2,
            res3=2,
            flags="3",
        )
        yield session


def test_setnull_sets_only_matching_cells(multi_tile_session):
    """Only the cell with value 3 becomes null (column, row, and depth start at 1)"""
    tools = Tools(session=multi_tile_session)
    make_volume(tools, "setnull_volume", "float", with_nulls=False)
    tools.r3_null(map="setnull_volume", setnull=3)
    assert null_cells(tools, "setnull_volume") == 1


def test_null_value_does_not_create_nulls(multi_tile_session):
    """Replacing nulls in a map without nulls leaves it without nulls"""
    tools = Tools(session=multi_tile_session)
    make_volume(tools, "no_null_volume", "float", with_nulls=False)
    tools.r3_null(map="no_null_volume", null=10)
    assert null_cells(tools, "no_null_volume") == 0
