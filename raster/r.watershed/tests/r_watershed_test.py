# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of r.watershed"""

import numpy as np
import pytest


@pytest.fixture
def cone_tools(session_tools):
    """A cone with its lowest cell in the middle, with and without a NULL cell

    The NULL cell in cone_with_null is next to the lowest cell, which is the
    only cell of lowest_cell.
    """
    session_tools.g_region(s=0, n=9, w=0, e=9, res=1)
    session_tools.r_mapcalc(expression="cone = abs(row() - 5) + abs(col() - 5)")
    session_tools.r_mapcalc(
        expression="cone_with_null = if(row() == 5 && col() == 4, null(), cone)"
    )
    session_tools.r_mapcalc(
        expression="lowest_cell = if(row() == 5 && col() == 5, 1, null())"
    )
    return session_tools


def assert_segmented_matches_ram(tools, **kwargs):
    """Assert that segmented and RAM modes give the same drainage and accumulation"""
    ram = tools.r_watershed(drainage=np.array, accumulation=np.array, **kwargs)
    segmented = tools.r_watershed(
        flags="m", drainage=np.array, accumulation=np.array, **kwargs
    )
    for segmented_array, ram_array in zip(segmented, ram, strict=True):
        np.testing.assert_array_equal(segmented_array, ram_array)


def test_segmented(cone_tools):
    """Segmented mode matches RAM mode"""
    assert_segmented_matches_ram(cone_tools, elevation="cone")


def test_segmented_depression(cone_tools):
    """Segmented mode matches RAM mode with a depression map"""
    assert_segmented_matches_ram(cone_tools, elevation="cone", depression="lowest_cell")


def test_segmented_depression_next_to_null(cone_tools):
    """Segmented mode matches RAM mode for a depression cell next to a NULL cell

    Segmented mode used to queue such a cell twice and fail with
    "bug in A* Search" (https://github.com/OSGeo/grass/issues/8434).
    """
    assert_segmented_matches_ram(
        cone_tools, elevation="cone_with_null", depression="lowest_cell"
    )
