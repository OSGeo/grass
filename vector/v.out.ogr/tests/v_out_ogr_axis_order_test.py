# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of the axis order of coordinates exported by v.out.ogr"""

import json
import os
import re
from io import StringIO
from pathlib import Path

import pytest

import grass.script as gs
from grass.tools import Tools


@pytest.mark.parametrize(
    ("epsg", "coordinates", "output_format", "options", "expected"),
    [
        ("4326", "10|50", "KML", {}, [10, 50]),
        ("4326", "10|50", "GeoJSON", {}, [10, 50]),
        # With this option, GDAL transforms the coordinates of GeoJSON, too.
        (
            "4326",
            "10|50",
            "GeoJSON",
            {"lco": "RFC7946=YES"},
            [10, 50],
        ),
        # The first axis of this projected CRS is northing. The point is its
        # origin.
        ("3035", "4321000|3210000", "KML", {}, [10, 52]),
    ],
    ids=[
        "kml_lat_lon",
        "geojson_lat_lon",
        "geojson_rfc7946_lat_lon",
        "kml_northing_first",
    ],
)
def test_longitude_is_written_first(
    tmp_path: Path,
    epsg: str,
    coordinates: str,
    output_format: str,
    options: dict[str, str],
    expected: list[float],
) -> None:
    """Longitude is first whatever the axis order of the project CRS"""
    project = tmp_path / "project"
    gs.create_project(project, epsg=epsg)
    with gs.setup.init(project, env=os.environ.copy()) as session:
        tools = Tools(env=session.env)
        tools.v_in_ascii(input=StringIO(coordinates), output="point")
        output = tmp_path / "output"
        tools.v_out_ogr(input="point", output=output, format=output_format, **options)

    text = output.read_text()
    if output_format == "KML":
        match = re.search(r"<coordinates>([^,]+),([^<]+)<", text)
        assert match
        written = [float(value) for value in match.groups()]
    else:
        # The spacing of GeoJSON output differs between GDAL versions.
        written = json.loads(text)["features"][0]["geometry"]["coordinates"]
    assert written == pytest.approx(expected)
