# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of the axis order of coordinates exported by v.out.ogr"""

import os
import re
from io import StringIO

import pytest

import grass.script as gs
from grass.tools import Tools


@pytest.mark.parametrize(
    ("output_format", "filename", "pattern"),
    [
        ("KML", "point.kml", r"<coordinates>([^,]+),([^<]+)<"),
        ("GeoJSON", "point.geojson", r'"coordinates": \[ ([^,]+), ([^ ]+) '),
    ],
)
def test_longitude_is_written_first(tmp_path, output_format, filename, pattern):
    """Longitude-latitude formats get longitude first from a lat-lon project"""
    project = tmp_path / "project"
    gs.create_project(project, epsg="4326")
    with gs.setup.init(project, env=os.environ.copy()) as session:
        tools = Tools(env=session.env)
        tools.v_in_ascii(input=StringIO("10|50"), output="point")
        output = tmp_path / filename
        tools.v_out_ogr(input="point", output=output, format=output_format)

    match = re.search(pattern, output.read_text())
    assert match
    assert [float(value) for value in match.groups()] == [10, 50]
