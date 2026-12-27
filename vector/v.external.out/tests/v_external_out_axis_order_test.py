# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test the coordinate order of vector maps written directly to KML"""

import os
import re
from io import StringIO

import grass.script as gs
from grass.tools import Tools


def test_kml_has_longitude_first(tmp_path):
    """Longitude and latitude were swapped in projects with a PROJ_EPSG file"""
    project = tmp_path / "project"
    gs.create_project(project, epsg="4326")
    # Older versions stored the EPSG code in this file.
    (project / "PERMANENT" / "PROJ_EPSG").write_text("epsg: 4326\n")
    output = tmp_path / "points.kml"
    with gs.setup.init(project, env=os.environ.copy()) as session:
        tools = Tools(session=session)
        tools.v_external_out(output=output, format="KML")
        tools.v_in_ascii(input=StringIO("10|50"), output="points")

    coordinates = re.search("<coordinates>(.*)</coordinates>", output.read_text())
    assert coordinates[1].split(",")[:2] == ["10", "50"]
