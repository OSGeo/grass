# SPDX-FileCopyrightText: 2027 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of r.sunhours"""

import os

import pytest

import grass.script as gs
from grass.tools import Tools


@pytest.fixture(scope="module")
def tools(tmp_path_factory):
    """Tools in a latitude-longitude project covering most of the Earth"""
    project = tmp_path_factory.mktemp("r_sunhours") / "latlong"
    gs.create_project(project, epsg=4326)
    with (
        gs.setup.init(project, env=os.environ.copy()) as session,
        Tools(session=session, overwrite=True) as session_tools,
    ):
        session_tools.g_region(n=80, s=-80, w=-100, e=100, res=10)
        yield session_tools


def value_at(tools, raster, longitude, latitude):
    """Return the value of a raster at the given place"""
    result = tools.r_what(map=raster, coordinates=(longitude, latitude), format="json")
    return result[0][raster]["value"]


@pytest.mark.parametrize(
    ("day", "latitude", "hours"),
    [
        (172, 75, 24),  # June, far north: the sun never sets
        (172, -75, 0),  # June, far south: the sun never rises
        (355, 75, 0),  # December, far north: the sun never rises
        (355, -75, 24),  # December, far south: the sun never sets
        (80, 45, 12),  # March equinox: day and night are equally long
    ],
)
def test_day_length(tools, day, latitude, hours):
    """Check the hours of sunshine on days when they are well known"""
    tools.r_sunhours(sunhour="sunhour", year=2023, day=day)
    assert value_at(tools, "sunhour", 5, latitude) == pytest.approx(hours, abs=0.1)


def test_default_time_is_greenwich(tools):
    """Check that at 12:00 the sun is high near Greenwich and low far from it"""
    tools.r_sunhours(elevation="elevation", year=2023, day=80, hour=12)
    assert value_at(tools, "elevation", 5, 45) > 45
    assert value_at(tools, "elevation", 95, 45) < 0
    assert value_at(tools, "elevation", -95, 45) < 0


def test_local_solar_time(tools):
    """Check that with -s and -t the sun is in the south at 12:00 everywhere"""
    tools.r_sunhours(azimuth="azimuth", year=2023, day=80, hour=12, flags="st")
    assert value_at(tools, "azimuth", 5, 45) == pytest.approx(180, abs=0.1)
    assert value_at(tools, "azimuth", 95, 45) == pytest.approx(180, abs=0.1)
    assert value_at(tools, "azimuth", -95, 45) == pytest.approx(180, abs=0.1)
