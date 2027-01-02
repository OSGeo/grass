# SPDX-FileCopyrightText: 2027 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test of exporting the category column with v.out.svg"""

import os
import xml.etree.ElementTree as ET
from io import StringIO

import grass.script as gs
from grass.tools import Tools


def test_category_column(tmp_path) -> None:
    """The category is written only once when its column is requested"""
    project = tmp_path / "xy_test"
    gs.create_project(project)
    with (
        gs.setup.init(project, env=os.environ.copy()) as session,
        Tools(session=session) as tools,
    ):
        tools.v_in_ascii(
            input=StringIO("1|2|30"),
            output="point",
            columns=["x integer", "y integer", "value integer"],
        )
        tools.v_out_svg(
            input="point",
            output=tmp_path / "out.svg",
            type="point",
            layer=1,
            attribute=["cat", "value"],
        )
    circle = ET.parse(tmp_path / "out.svg").find(
        ".//{http://www.w3.org/2000/svg}circle"
    )
    assert circle.get("{http://grass.itc.it/2006/gg}cat") == "1"
    assert circle.get("{http://grass.itc.it/2006/gg}value") == "30"
