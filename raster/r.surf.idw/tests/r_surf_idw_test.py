# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests for r.surf.idw"""

import pytest

from grass.tools import ToolError, Tools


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
