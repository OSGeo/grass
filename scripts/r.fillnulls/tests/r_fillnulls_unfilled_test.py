# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test that r.fillnulls reports cells which it did not fill"""

import os

import pytest

import grass.script as gs
from grass.tools import Tools


@pytest.fixture
def tools(tmp_path):
    """Tools in an XY project with a region which is long and narrow"""
    project = tmp_path / "xy_test"
    gs.create_project(project)
    with (
        gs.setup.init(project, env=os.environ.copy()) as session,
        Tools(session=session, consistent_return_value=True) as tools,
    ):
        tools.g_region(s=0, n=40, w=0, e=900, res=1)
        yield tools


def fill(tools):
    """Fill the holes and return the messages and the number of NULL cells"""
    result = tools.r_fillnulls(input="holes", output="filled", method="bicubic")
    stats = tools.r_univar(map="filled", format="json")
    return result.stderr, stats["null_cells"]


def test_unfilled_cells_are_reported(tools):
    """The number of cells left in a large hole is in a warning"""
    tools.r_mapcalc(expression="holes = if(col() > 100 && col() < 800, null(), col())")
    messages, null_cells = fill(tools)
    assert null_cells > 0
    assert f"{null_cells} NULL cells were not filled" in messages


def test_no_warning_when_filled(tools):
    """There is no warning when all cells are filled"""
    tools.r_mapcalc(expression="holes = if(col() > 100 && col() < 120, null(), col())")
    messages, null_cells = fill(tools)
    assert null_cells == 0
    assert "not filled" not in messages


def test_masked_cells_are_not_reported(tools):
    """Cells hidden by a mask are not counted as not filled"""
    tools.r_mapcalc(expression="holes = if(col() > 100 && col() < 120, null(), col())")
    tools.r_mapcalc(expression="area = if(col() <= 300, 1, null())")
    tools.r_mask(raster="area")
    messages, null_cells = fill(tools)
    assert null_cells == 600 * 40
    assert "not filled" not in messages
