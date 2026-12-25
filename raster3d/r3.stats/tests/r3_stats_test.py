# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test r3.stats

The reference files in the data directory come from the former shell test.
test_volume_<type>_stats_<N>.ref is the expected r3.stats output with N steps
and test_volume_<type>_stats_e.ref the expected output of the -e flag.
"""

import os
from pathlib import Path

import pytest

import grass.script as gs
from grass.tools import Tools

DATA_DIR = Path(__file__).parent / "data"

# Map type, number of steps (None for the -e flag)
CASES = [
    ("float", 1),
    ("float", 2),
    ("float", 7),
    ("float", 14),
    ("float", 21),
    ("float", None),
    ("double", 1),
    ("double", 3),
    ("double", 9),
    ("double", 18),
    ("double", 22),
    ("double", None),
]


@pytest.fixture(scope="module")
def volume_session(tmp_path_factory):
    """Session with float and double 3D rasters containing nulls (scope: module)"""
    project = tmp_path_factory.mktemp("r3_stats") / "xy_test"
    gs.create_project(project)
    with (
        gs.setup.init(project, env=os.environ.copy()) as session,
        Tools(session=session) as tools,
    ):
        tools.g_region(s=0, n=80, w=0, e=120, b=0, t=50, res=10, res3=10)
        tools.r3_mapcalc(expression="volume_float = float(col() + row() + depth())")
        tools.r3_mapcalc(expression="volume_double = double(col() + row() + depth())")
        tools.r3_mapcalc(
            expression="volume_float_null = if(row() == 1 || row() == 5, null(), volume_float)"
        )
        tools.r3_mapcalc(
            expression="volume_double_null = if(row() == 2 || row() == 6, null(), volume_double)"
        )
        yield session


@pytest.mark.parametrize(("map_type", "nsteps"), CASES)
def test_stats_matches_reference(volume_session, map_type, nsteps):
    """Output of r3.stats matches the reference file"""
    tools = Tools(session=volume_session)
    if nsteps is None:
        result = tools.r3_stats(input=f"volume_{map_type}_null", flags="e")
        name = f"test_volume_{map_type}_stats_e.ref"
    else:
        result = tools.r3_stats(input=f"volume_{map_type}_null", nsteps=nsteps)
        name = f"test_volume_{map_type}_stats_{nsteps}.ref"
    assert result.stdout == (DATA_DIR / name).read_text()
