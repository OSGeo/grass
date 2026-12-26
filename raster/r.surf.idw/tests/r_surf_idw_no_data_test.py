# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test r.surf.idw with no data to interpolate from"""

import grass.script as gs
from grass.tools import Tools


def test_no_data_in_region_is_an_error(tmp_path):
    """An all-NULL input stops with an error message instead of a crash"""
    project = tmp_path / "project"
    gs.create_project(project)
    with gs.setup.init(project) as session:
        tools = Tools(session=session, errors="ignore", capture_stderr=True)
        tools.g_region(rows=10, cols=10)
        tools.r_mapcalc(expression="empty = null()")

        result = tools.r_surf_idw(input="empty", output="interpolated")

        assert result.returncode == 1
        assert "No non-NULL cells" in result.stderr
