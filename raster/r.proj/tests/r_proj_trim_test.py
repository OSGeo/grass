# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test that trimming the output region of r.proj keeps the input data"""

import os

import grass.script as gs
from grass.tools import Tools


def test_coarse_input_is_not_cut(tmp_path):
    """The default output has as many cells with data as without trimming

    The input is a single column of coarse cells, so the cell centers lie on
    one line and do not span the area the cells cover.
    """
    source = tmp_path / "source"
    destination = tmp_path / "destination"
    gs.create_project(source, epsg="4326")
    with gs.setup.init(source, env=os.environ.copy()) as session:
        tools = Tools(session=session)
        tools.g_region(n=60, s=40, w=10, e=20, res=10)
        tools.r_mapcalc(expression="constant = 1")

    gs.create_project(destination, epsg="32633")
    with gs.setup.init(destination, env=os.environ.copy()) as session:
        tools = Tools(session=session, overwrite=True)
        tools.g_region(n=7000000, s=4000000, w=0, e=1000000, res=10000)
        cells = []
        for flags in ("", "n"):
            tools.r_proj(
                project="source",
                mapset="PERMANENT",
                input="constant",
                output="projected",
                flags=flags,
            )
            cells.append(tools.r_univar(map="projected", format="json")["n"])

        assert cells[0] == cells[1]
