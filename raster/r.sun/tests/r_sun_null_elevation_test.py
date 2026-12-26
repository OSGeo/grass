# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of r.sun shadows with NULL cells in the elevation"""

import numpy as np
import pytest

from grass.script import array as garray


@pytest.fixture
def wall_tools(session_tools):
    """Tools in a mapset with a wall on a plain, with and without NULL cells"""
    session_tools.g_region(n=220041, s=220000, w=635000, e=635041, res=1)
    session_tools.r_mapcalc(
        expression="full = if(row() == 26 && col() >= 13 && col() <= 29, 110.0, 100.0)"
    )
    # NULL cells east of the observed cell, not in the direction of the wall.
    session_tools.r_mapcalc(
        expression="hole = if(col() == 31 && row() >= 20 && row() <= 22, null(), full)"
    )
    # NULL cells between the observed cell and the wall.
    session_tools.r_mapcalc(expression="gap = if(row() == 23, null(), full)")
    return session_tools


@pytest.mark.parametrize("time", [{"step": 0.5}, {"time": 12}])
@pytest.mark.parametrize("name", ["hole", "gap"])
def test_wall_casts_shadow_despite_null(wall_tools, name, time):
    """NULL cells do not change radiation in a cell shaded by a wall"""
    # Array index of the observed cell, 5 m north of the wall.
    cell = (20, 20)
    reference = wall_tools.r_sun(elevation="full", day=80, beam_rad=np.array, **time)
    result = wall_tools.r_sun(elevation=name, day=80, beam_rad=np.array, **time)
    assert result[cell] == pytest.approx(reference[cell], abs=0.01)


@pytest.mark.parametrize("time", [{"step": 0.5}, {"time": 9}])
def test_null_acts_as_deep_hole(session_in_mapset, session_tools, time):
    """Scattered NULL cells give the same shadows as very deep holes"""
    session_tools.g_region(n=220041, s=220000, w=635000, e=635041, res=1)
    session_tools.r_mapcalc(expression="noise = rand(0.0, 1.0)", seed=1)
    session_tools.r_mapcalc(
        expression="nulls = if(noise < 0.05, null(), if(noise > 0.97, 108.0, 100.0))"
    )
    session_tools.r_mapcalc(expression="holes = if(isnull(nulls), -30000.0, nulls)")
    session_tools.r_sun(elevation="holes", day=80, beam_rad="reference", **time)
    session_tools.r_sun(elevation="nulls", day=80, beam_rad="result", **time)
    # Unlike np.array as a tool parameter, this can represent NULL as NaN.
    elevation, reference, result = (
        garray.array(name, null=np.nan, env=session_in_mapset.env)
        for name in ("nulls", "reference", "result")
    )
    reference[np.isnan(elevation)] = np.nan
    assert np.isnan(elevation).any()
    np.testing.assert_allclose(result, reference, atol=0.01)
