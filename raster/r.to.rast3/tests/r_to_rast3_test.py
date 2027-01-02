# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test r.to.rast3

The reference files in the data directory come from the former shell test.
Each holds the expected r3.out.ascii output of the 3D raster named in the file,
test_volume_<name>.ref.
"""

import os
from pathlib import Path

import pytest

import grass.script as gs
from grass.tools import Tools

DATA_DIR = Path(__file__).parent / "data"

# Result name, input rasters, tile size and 2D resolution of the region.
# Voxel resolution is 10 in all cases. The last case has a 2D resolution
# different from the 3D one.
CASES = [
    ("6_raster", "elev_1,elev_2,elev_3,elev_4,elev_5", 1, 10),
    ("3_raster", "elev_1,elev_2,elev_3", 1, 10),
    ("float_raster", "elev_float", 2, 10),
    ("double_raster", "elev_double", 2, 10),
    ("double_raster_res", "elev_double", 2, 5),
]


@pytest.fixture(scope="module")
def raster_session(tmp_path_factory):
    """Session with 2D rasters of constant values and with nulls (scope: module)"""
    project = tmp_path_factory.mktemp("r_to_rast3") / "xy_test"
    gs.create_project(project)
    with (
        gs.setup.init(project, env=os.environ.copy()) as session,
        Tools(session=session) as tools,
    ):
        tools.g_region(s=0, n=80, w=0, e=100, b=0, t=50, res=10, res3=10, flags="3")
        tools.r_mapcalc(
            expression="elev_double = double(if(row() == 2, null(), row()))"
        )
        tools.r_mapcalc(expression="elev_float = float(if(row() == 2, null(), row()))")
        # Heights in the middle of the voxel levels
        for number, value in enumerate([5, 15, 25, 35, 45], start=1):
            tools.r_mapcalc(expression=f"elev_{number} = {value}")
        yield session


@pytest.mark.parametrize(("name", "inputs", "tilesize", "resolution"), CASES)
def test_volume_matches_reference(raster_session, name, inputs, tilesize, resolution):
    """The r.to.rast3 result matches the reference file"""
    tools = Tools(session=raster_session)
    tools.g_region(res=resolution)
    output = f"test_volume_{name}"
    tools.r_to_rast3(input=inputs, output=output, tilesize=tilesize)
    data = tools.r3_out_ascii(input=output, precision=0).stdout
    assert data == (DATA_DIR / f"{output}.ref").read_text()
