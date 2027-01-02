# SPDX-License-Identifier: GPL-2.0-or-later
"""Test sampling several raster time series into the same vector table."""

import os

import grass.script as gs
from grass.tools import Tools


def test_multiple_strds(tmp_path):
    """Each date gets one column per dataset, in the requested order."""
    project = tmp_path / "project"
    gs.create_project(project)
    with gs.setup.init(project, env=os.environ.copy()) as session:
        tools = Tools(session=session)
        tools.g_region(n=1, s=0, e=1, w=0, res=1)
        tools.v_random(output="points", npoints=1, seed=1)
        for dataset, value in [("rain", 100), ("temp", 200)]:
            for month in (1, 2):
                tools.r_mapcalc(expression=f"{dataset}_{month} = {value + month}")
            tools.t_create(
                type="strds", output=dataset, title=dataset, description=dataset
            )
            tools.t_register(
                flags="i",
                input=dataset,
                maps=f"{dataset}_1,{dataset}_2",
                start="2001-01-01",
                increment="1 month",
            )

        tools.v_what_strds(input="points", strds="rain,temp", output="both")
        assert tools.v_db_select(map="both").text.splitlines() == [
            "cat|rain_2001_01_01|temp_2001_01_01|rain_2001_02_01|temp_2001_02_01",
            "1|101|201|102|202",
        ]

        tools.v_what_strds(
            input="points",
            strds="temp@PERMANENT,rain@PERMANENT",
            t_where="start_time >= '2001-02-01'",
            output="february",
        )
        assert tools.v_db_select(map="february").text.splitlines() == [
            "cat|temp_2001_02_01|rain_2001_02_01",
            "1|202|102",
        ]
