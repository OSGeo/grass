# SPDX-FileCopyrightText: 2027 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of r.sunmask"""

import os

import pytest

import grass.script as gs
from grass.tools import Tools


@pytest.fixture
def tools(tmp_path):
    """Tools in an XY project with a 7x7 region"""
    project = tmp_path / "xy_test"
    gs.create_project(project)
    with (
        gs.setup.init(project, env=os.environ.copy()) as session,
        Tools(session=session) as tools,
    ):
        tools.g_region(s=1000, n=1007, w=2000, e=2007, res=1)
        yield tools


def shadow_cells(tools, **kwargs) -> set[tuple[int, int]]:
    """Run r.sunmask and return the (row, column) pairs which are in shadow"""
    tools.r_sunmask(output="shadow", overwrite=True, **kwargs)
    text = tools.r_out_ascii(input="shadow", output="-", null_value=0, flags="h").text
    return {
        (row, col)
        for row, line in enumerate(text.splitlines(), start=1)
        for col, value in enumerate(line.split(), start=1)
        if value == "1"
    }


@pytest.mark.parametrize("map_type", ["int", "float", "double"])
@pytest.mark.parametrize(
    ("azimuth", "expected"),
    [
        (0, {(5, 4), (6, 4)}),
        (90, {(4, 3), (4, 2)}),
        (180, {(3, 4), (2, 4)}),
        (270, {(4, 5), (4, 6)}),
    ],
)
def test_shadow_of_peak(tools, map_type, azimuth, expected):
    """A peak 5 m above a plain shades two cells on the side opposite to the sun

    With the sun at 60 degrees, the shadow is 5 / tan(60) = 2.9 m long.
    """
    tools.r_mapcalc(
        expression=f"elevation = {map_type}(if(row() == 4 && col() == 4, 15, 10))"
    )
    cells = shadow_cells(tools, elevation="elevation", altitude=60, azimuth=azimuth)
    assert cells == expected


def test_shadow_gets_longer_with_lower_sun(tools):
    """The shadow length depends on the altitude of the sun"""
    tools.r_mapcalc(expression="elevation = if(col() == 7, 12.5, 10.0)")
    lengths = [
        len(shadow_cells(tools, elevation="elevation", altitude=altitude, azimuth=90))
        // 7
        for altitude in (80, 45, 35, 25)
    ]
    # 2.5 / tan(altitude) is 0.4, 2.5, 3.6, and 5.4 m.
    assert lengths == [0, 2, 3, 5]


@pytest.mark.parametrize("map_type", ["int", "float", "double"])
def test_null_cells_are_not_in_shadow(tools, map_type):
    """Cells without elevation are neither in shadow nor cast one"""
    tools.r_mapcalc(
        expression=f"elevation = if(row() == 4 && col() == 4, null(), {map_type}(10))"
    )
    assert not shadow_cells(tools, elevation="elevation", altitude=45, azimuth=90)


def test_zero_elevation(tools):
    """Zero elevation is ignored unless the z flag is used"""
    tools.r_mapcalc(expression="elevation = if(row() == 4 && col() == 4, 5, 0)")
    params = {"elevation": "elevation", "altitude": 60, "azimuth": 90}
    assert not shadow_cells(tools, **params)
    assert shadow_cells(tools, flags="z", **params) == {(4, 3), (4, 2)}


@pytest.mark.parametrize("azimuth", range(0, 361, 15))
def test_all_sun_directions(tools, azimuth):
    """A hill gentler than the sun has no shadows with any azimuth

    The edges are the lowest part, so the search for shadows goes on until it
    leaves the region on all sides.
    """
    tools.r_mapcalc(
        expression="elevation = 10 - 0.01 * max(abs(row() - 4), abs(col() - 4))"
    )
    assert not shadow_cells(tools, elevation="elevation", altitude=1, azimuth=azimuth)


def test_sun_position(tmp_path):
    """The sun position matches the example in the documentation"""
    project = tmp_path / "ll_test"
    gs.create_project(project, epsg="4326")
    with (
        gs.setup.init(project, env=os.environ.copy()) as session,
        Tools(session=session) as tools,
    ):
        tools.g_region(s=35, n=36, w=-79, e=-78, res=0.1)
        tools.r_mapcalc(expression="elevation = 1")
        result = tools.r_sunmask(
            flags="sg",
            elevation="elevation",
            east=-78.678856,
            north=35.736160,
            year=2012,
            month=2,
            day=22,
            hour=10,
            minute=30,
            timezone=-5,
        ).keyval
    assert result["sunazimuth"] == pytest.approx(143.006409, abs=1e-3)
    assert result["sunangleabovehorizon"] == pytest.approx(36.233879, abs=1e-3)
    assert result["sunrise"].startswith("06:58")
    assert result["sunset"].startswith("17:58")
