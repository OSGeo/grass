# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test r3.cross.rast

The reference files in the data directory come from the former shell test.
Each holds the expected r.out.ascii output of the raster named in the file,
test_cross_section_<name>.ref.
"""

import os
from pathlib import Path

import pytest

import grass.script as gs
from grass.tools import Tools

DATA_DIR = Path(__file__).parent / "data"

# Name of the result and of the elevation raster it is computed with.
# Slices 0 and 1 are identical and the last slice is all null because the
# elevation is at or above the top of the volume.
CASES = [
    ("slice_0", "elev_0"),
    ("slice_1", "elev_1"),
    ("slice_2", "elev_2"),
    ("slice_3", "elev_3"),
    ("slice_4", "elev_4"),
    ("slice_5", "elev_5"),
    ("slice_NAN", "elev_NAN"),
    ("result", "elev_cross"),
]


@pytest.fixture(scope="module")
def cross_session(tmp_path_factory):
    """Session with a 3D raster with nulls and elevation rasters (scope: module)"""
    project = tmp_path_factory.mktemp("r3_cross_rast") / "xy_test"
    gs.create_project(project)
    with (
        gs.setup.init(project, env=os.environ.copy()) as session,
        Tools(session=session) as tools,
    ):
        tools.g_region(s=0, n=80, w=0, e=100, b=0, t=50, res=10, res3=10, flags="3")
        # Elevations from the bottom to the top of the volume
        for name, value in [(0, 0), (1, 5), (2, 15), (3, 25), (4, 35), (5, 45)]:
            tools.r_mapcalc(expression=f"elev_{name} = {value}")
        tools.r_mapcalc(expression="elev_NAN = 50")
        tools.r_mapcalc(expression="elev_cross = float(col() * 5)")
        tools.r3_mapcalc(expression="volume = col() + row() + depth()")
        tools.r3_mapcalc(
            expression="volume_null = if(row() == 1 || row() == 5, null(), volume)"
        )
        yield session


@pytest.mark.parametrize(("name", "elevation"), CASES)
def test_cross_section_matches_reference(cross_session, name, elevation):
    """The r3.cross.rast result matches the reference file"""
    tools = Tools(session=cross_session)
    output = f"test_cross_section_{name}"
    tools.r3_cross_rast(input="volume_null", elevation=elevation, output=output)
    data = tools.r_out_ascii(input=output).stdout
    assert data == (DATA_DIR / f"{output}.ref").read_text()
