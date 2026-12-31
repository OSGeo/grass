"""Test t.rast3d.mapcalc

SPDX-FileCopyrightText: 2026 Vaclav Petras
SPDX-FileCopyrightText: 2026 GRASS Development Team
SPDX-License-Identifier: GPL-2.0-or-later
"""

import os

import pytest

import grass.script as gs
from grass.tools import Tools


@pytest.fixture
def str3ds_session(tmp_path):
    """Session with two space-time 3D raster datasets (scope: function)

    Dataset volumes has maps vol_1 = 1 and vol_2 = 2, dataset others has
    maps oth_1 = 10 and oth_2 = 20. Both have daily intervals starting on
    2001-01-01.
    """
    project = tmp_path / "project"
    gs.create_project(project)
    with (
        gs.setup.init(project, env=os.environ.copy()) as session,
        Tools(session=session) as tools,
    ):
        tools.g_region(s=0, n=3, w=0, e=4, b=0, t=2, res=1, res3=1, tbres=1)
        for dataset, maps in [
            ("volumes", {"vol_1": 1, "vol_2": 2}),
            ("others", {"oth_1": 10, "oth_2": 20}),
        ]:
            for name, value in maps.items():
                tools.r3_mapcalc(expression=f"{name} = {value}")
            tools.t_create(
                type="str3ds",
                temporaltype="absolute",
                output=dataset,
                title=dataset,
                description=dataset,
            )
            tools.t_register(
                type="raster_3d",
                flags="i",
                input=dataset,
                maps=",".join(maps),
                start="2001-01-01",
                increment="1 day",
            )
        yield session


def check_output(tools, dataset, expected_values):
    """Check the number of maps, their start dates, and their values"""
    info = tools.t_info(type="str3ds", input=dataset, flags="g").keyval
    assert info["number_of_maps"] == len(expected_values)
    rows = tools.t_rast3d_list(input=dataset, columns="name,start_time", format="json")[
        "data"
    ]
    assert [row["start_time"][:10] for row in rows] == ["2001-01-01", "2001-01-02"]
    for row, expected in zip(rows, expected_values, strict=True):
        stats = tools.r3_univar(map=row["name"], flags="g").keyval
        assert stats["min"] == expected
        assert stats["max"] == expected


def test_one_input(str3ds_session):
    """Output dataset has one map per input map with the computed values"""
    tools = Tools(session=str3ds_session)
    tools.t_rast3d_mapcalc(
        inputs="volumes",
        expression="volumes * 2",
        output="doubled",
        basename="doubled",
    )
    check_output(tools, "doubled", [2, 4])


def test_two_inputs(str3ds_session):
    """Maps of two datasets with the same intervals are combined"""
    tools = Tools(session=str3ds_session)
    tools.t_rast3d_mapcalc(
        inputs="volumes,others",
        expression="volumes + others",
        output="sums",
        basename="sums",
    )
    check_output(tools, "sums", [11, 22])
