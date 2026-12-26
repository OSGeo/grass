# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of r.external with signed 8-bit integer rasters"""

import os
import re
import struct

import pytest

import grass.script as gs
from grass.tools import Tools


def test_int8_values(tmp_path):
    """Each one-byte value is read on its own, including negative ones"""
    values = [-128, -5, -1, 0, 1, 127]
    (tmp_path / "input.bin").write_bytes(struct.pack("6b", *values))
    vrt = tmp_path / "input.vrt"
    vrt.write_text(
        '<VRTDataset rasterXSize="6" rasterYSize="1">'
        "<GeoTransform>0, 1, 0, 1, 0, -1</GeoTransform>"
        '<VRTRasterBand dataType="Int8" band="1" subClass="VRTRawRasterBand">'
        '<SourceFilename relativeToVRT="1">input.bin</SourceFilename>'
        "</VRTRasterBand></VRTDataset>"
    )
    project = tmp_path / "project"
    gs.create_project(project)
    with gs.setup.init(project, env=os.environ.copy()) as session:
        tools = Tools(env=session.env)
        gdal_version = re.search(
            r"GDAL/OGR: (\d+)\.(\d+)", tools.g_version(flags="e").text
        )
        if gdal_version and tuple(map(int, gdal_version.groups())) < (3, 7):
            pytest.skip("Int8 was added in GDAL 3.7")
        tools.r_external(input=vrt, output="linked", flags="o")
        tools.g_region(raster="linked")
        output = tools.r_out_ascii(input="linked", output="-", flags="h").text

    assert [int(value) for value in output.split()] == values
