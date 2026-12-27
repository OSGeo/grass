# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests that g.region rejects map names which do not fit into GNAME_MAX"""

import os

import pytest

import grass.script as gs
from grass.tools import Tools, ToolError

# Same as GNAME_MAX in include/grass/gis.h
GNAME_MAX = 256


@pytest.mark.parametrize(
    ("parameter", "message"),
    [
        ("raster", "Raster map name too long"),
        ("vector", "Vector map name too long"),
    ],
)
@pytest.mark.parametrize("length", [GNAME_MAX, 10 * GNAME_MAX])
def test_name_too_long(tmp_path, parameter, message, length):
    """A name which does not fit with the terminating null byte is rejected"""
    project = tmp_path / "test"
    gs.create_project(project)
    with (
        gs.setup.init(project, env=os.environ.copy()) as session,
        Tools(session=session) as tools,
        pytest.raises(ToolError, match=message),
    ):
        tools.g_region(**{parameter: "a" * length})
