# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test of exporting many attribute columns with v.out.svg"""

import os
import xml.etree.ElementTree as ET
from io import StringIO

import grass.script as gs
from grass.tools import Tools


def test_many_columns(tmp_path) -> None:
    """All requested columns are exported regardless of their number"""
    columns = [f"c{i}" for i in range(20)]
    values = [str(i * 10) for i in range(20)]
    project = tmp_path / "xy_test"
    gs.create_project(project)
    with (
        gs.setup.init(project, env=os.environ.copy()) as session,
        Tools(session=session) as tools,
    ):
        tools.v_in_ascii(
            input=StringIO("|".join(["1", "2", *values])),
            output="point",
            columns=[
                "x integer",
                "y integer",
                *(f"{name} integer" for name in columns),
            ],
        )
        tools.v_out_svg(
            input="point",
            output=tmp_path / "out.svg",
            type="point",
            layer=1,
            attribute=columns,
        )
    circle = ET.parse(tmp_path / "out.svg").find(
        ".//{http://www.w3.org/2000/svg}circle"
    )
    exported = [
        circle.get(f"{{http://grass.itc.it/2006/gg}}{name}") for name in columns
    ]
    assert exported == values
