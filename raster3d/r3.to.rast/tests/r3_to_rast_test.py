# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test r3.to.rast

The reference files in the data directory come from the former shell test.
Each holds the expected r.out.ascii output of one slice,
test_raster_slice_<name>_<slice number>.ref.
"""

import os
from pathlib import Path

import pytest

import grass.script as gs
from grass.tools import Tools

DATA_DIR = Path(__file__).parent / "data"

# Result name, input map and 2D resolution of the computational region.
# The first two cases use the same raster and voxel resolution, the others
# resample the slices with nearest neighbor. With 7.5, the center of the sixth
# row is exactly on the boundary between two rows of the null-containing voxel
# data and is taken from the southern one, which is null in the references.
CASES = [
    ("1", "volume_null", 10),
    ("float", "volume_null_float", 10),
    ("2", "volume_null", 7.5),
    ("3", "volume_null", 5),
]
SLICES = 5


@pytest.fixture(scope="module")
def volume_session(tmp_path_factory):
    """Session with double and float 3D rasters with nulls (scope: module)"""
    project = tmp_path_factory.mktemp("r3_to_rast") / "xy_test"
    gs.create_project(project)
    with (
        gs.setup.init(project, env=os.environ.copy()) as session,
        Tools(session=session) as tools,
    ):
        tools.g_region(s=0, n=80, w=0, e=120, b=0, t=50, res=10, res3=10, flags="3")
        tools.r3_mapcalc(expression="volume = double(col() + row() + depth())")
        tools.r3_mapcalc(
            expression="volume_null = if(row() == 1 || row() == 5, null(), volume)"
        )
        tools.r3_mapcalc(expression="volume_null_float = float(volume_null)")
        yield session


@pytest.mark.parametrize(("name", "input_map", "resolution"), CASES)
def test_slices_match_reference(volume_session, name, input_map, resolution):
    """Each slice created by r3.to.rast matches its reference file"""
    tools = Tools(session=volume_session)
    tools.g_region(res=resolution)
    output = f"test_raster_slice_{name}"
    tools.r3_to_rast(input=input_map, output=output)
    for number in range(1, SLICES + 1):
        slice_name = f"{output}_{number:05d}"
        data = tools.r_out_ascii(input=slice_name).stdout
        assert data == (DATA_DIR / f"{slice_name}.ref").read_text()
