# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of r.sun with NULL cells in input maps other than elevation"""

import numpy as np
import pytest

from grass.script import array as garray

VALUES = {
    "aspect": 180,
    "slope": 20,
    "linke": 3,
    "albedo": 0.2,
    "lat": 35.7,
    "long": -78.7,
    "coeff_bh": 0.8,
    "coeff_dh": 0.8,
}


@pytest.fixture
def check_null_input(session_in_mapset, session_tools):
    """Function comparing results with and without NULL cells in one input map"""

    def check(name, others=(), null_output=True, **options):
        inputs = {key: key for key in (*others, name)}
        for key in inputs:
            session_tools.r_mapcalc(expression=f"{key} = float({VALUES[key]})")
        # NULL on the wall and in the last 10 columns.
        session_tools.r_mapcalc(
            expression=f"nulls = if(row() == 26 || col() > 31, null(), {name})"
        )
        options = {"elevation": "elevation", "day": 80, **options}
        session_tools.r_sun(**inputs, **options, glob_rad="reference")
        session_tools.r_sun(**{**inputs, name: "nulls"}, **options, glob_rad="result")
        # Unlike np.array as a tool parameter, this can represent NULL as NaN.
        reference, result = (
            garray.array(output, null=np.nan, env=session_in_mapset.env)
            for output in ("reference", "result")
        )
        if null_output:
            reference[25, :] = np.nan
            reference[:, 31:] = np.nan
        np.testing.assert_allclose(result, reference, atol=0.01)

    session_tools.g_region(n=220041, s=220000, w=635000, e=635041, res=1)
    session_tools.r_mapcalc(
        expression="elevation = if(row() == 26 && col() >= 13 && col() <= 29, 110.0, 100.0)"
    )
    return check


@pytest.mark.parametrize("others", [(), ("aspect", "slope")])
@pytest.mark.parametrize("name", [name for name in VALUES if name != "long"])
def test_null_input(check_null_input, name, others):
    """NULL input gives NULL output, but the wall still casts a shadow"""
    # The lat map can only be used together with the long map.
    pair = ("long",) if name == "lat" else ()
    check_null_input(name, (*others, *pair), time=11)


def test_null_input_daily(check_null_input):
    """NULL slope does not remove the wall from daily sums"""
    check_null_input("slope", ("aspect",), step=1)


def test_null_long_with_civil_time(check_null_input):
    """NULL longitude gives NULL output when civil time is used"""
    check_null_input("long", time=11, civil_time=-5)


def test_null_long_without_civil_time(check_null_input):
    """NULL longitude is ignored when civil time is not used"""
    check_null_input("long", ("lat",), null_output=False, time=11)
