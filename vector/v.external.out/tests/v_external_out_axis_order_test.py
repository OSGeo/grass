# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test the coordinate order of vector maps written directly to KML"""

import os
import re
from io import StringIO
from pathlib import Path

import pytest

import grass.script as gs
from grass.tools import Tools


@pytest.mark.parametrize(
    ("epsg", "coordinates", "expected"),
    [
        ("4326", "10|50", [10, 50]),
        # The first axis of this projected CRS is northing. The point is its
        # origin.
        ("3035", "4321000|3210000", [10, 52]),
    ],
    ids=["lat_lon", "northing_first"],
)
def test_kml_has_longitude_first(
    tmp_path: Path, epsg: str, coordinates: str, expected: list[float]
) -> None:
    """Longitude is first in projects with a PROJ_EPSG file"""
    project = tmp_path / "project"
    gs.create_project(project, epsg=epsg)
    # Older versions stored the EPSG code in this file.
    (project / "PERMANENT" / "PROJ_EPSG").write_text(f"epsg: {epsg}\n")
    output = tmp_path / "points.kml"
    with gs.setup.init(project, env=os.environ.copy()) as session:
        tools = Tools(session=session)
        tools.v_external_out(output=output, format="KML")
        tools.v_in_ascii(input=StringIO(coordinates), output="points")

    match = re.search("<coordinates>(.*)</coordinates>", output.read_text())
    assert match
    written = [float(value) for value in match[1].split(",")[:2]]
    assert written == pytest.approx(expected)
