# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests for v.external.out"""

import sqlite3
from contextlib import closing
from io import StringIO
from pathlib import Path

from grass.script.setup import SessionHandle
from grass.tools import Tools


def test_write_with_creation_options(
    xy_dataset_session: SessionHandle, tmp_path: Path
) -> None:
    """Writing a vector map with creation options must apply all of them and not crash"""
    tools = Tools(session=xy_dataset_session)
    path = tmp_path / "output.gpkg"
    tools.v_external_out(
        output=path, format="GPKG", options="SPATIAL_INDEX=NO,GEOMETRY_NAME=shape"
    )
    tools.v_in_ascii(input=StringIO("1|1\n"), output="points")
    with closing(sqlite3.connect(path)) as connection:
        tables = [
            row[0] for row in connection.execute("SELECT name FROM sqlite_master")
        ]
        columns = [row[1] for row in connection.execute("PRAGMA table_info(points)")]
    assert "points" in tables
    assert "shape" in columns
    assert not [name for name in tables if name.startswith("rtree_")]
