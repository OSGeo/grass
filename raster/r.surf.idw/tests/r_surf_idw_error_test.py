# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests for the interpolation error output (-e) of r.surf.idw"""

import pytest


@pytest.mark.parametrize(
    ("condition", "cells_with_error", "error_range"),
    [
        # The only data cell has no other point to interpolate from
        ("row() == 3 && col() == 3", 0, None),
        # Each data cell is the only one in its row
        ("(row() == 1 && col() == 1) || (row() == 4 && col() == 4)", 2, (-3, 3)),
    ],
)
def test_error_output_with_sparse_data(
    session_tools, condition, cells_with_error, error_range
):
    """Data cells alone in their row must not crash the -e flag"""
    # The data cells have the values 7 and 10
    session_tools.r_mapcalc(
        expression=f"points = if({condition}, if(row() == 1, 7, 10), null())"
    )
    session_tools.r_surf_idw(input="points", output="error", flags="e")
    session_tools.r_mapcalc(
        expression="error_at_points = if(isnull(points), null(), error)"
    )
    stats = session_tools.r_univar(map="error_at_points", format="json")
    assert stats["n"] == cells_with_error
    if error_range:
        assert (stats["min"], stats["max"]) == error_range
