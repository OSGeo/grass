# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests for r.surf.idw"""

import pytest

from grass.tools import ToolError, Tools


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
    session_tools: Tools, condition, cells_with_error, error_range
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


def test_all_null_input_is_an_error(session_tools: Tools) -> None:
    """An all-NULL input stops with an error message instead of a crash"""
    session_tools.r_mapcalc(expression="empty = null()")
    with pytest.raises(ToolError, match="No non-NULL cells"):
        session_tools.r_surf_idw(input="empty", output="interpolated")


def test_region_without_data_is_an_error(session_tools: Tools) -> None:
    """A region outside of the input data stops with an error message"""
    session_tools.g_region(s=100, n=105, w=100, e=106, res=1)
    with pytest.raises(ToolError, match="No non-NULL cells"):
        session_tools.r_surf_idw(input="rows_raster", output="interpolated")
