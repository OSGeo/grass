# SPDX-FileCopyrightText: 2026 Vaclav Petras
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later
"""Test that database drivers start when GISBASE is a long path"""

import os
import sys
from io import StringIO

import pytest

import grass.script as gs
from grass.tools import Tools


@pytest.fixture
def long_gisbase_session(tmp_path):
    """Session with GISBASE pointing to the installation through a long path

    The path to a driver, GISBASE/driver/db/<name>, is longer than 256
    characters.
    """
    project = tmp_path / "xy_test"
    gs.create_project(project)
    with gs.setup.init(project, env=os.environ.copy()) as session:
        long_dir = tmp_path / ("a" * 100) / ("b" * 100)
        long_dir.mkdir(parents=True)
        long_gisbase = long_dir / "grass"
        try:
            long_gisbase.symlink_to(session.env["GISBASE"], target_is_directory=True)
        except OSError as error:
            pytest.skip(f"Cannot create a symbolic link: {error}")
        session.env["GISBASE"] = str(long_gisbase)
        assert len(str(long_gisbase / "driver" / "db" / "sqlite")) > 256
        yield session


@pytest.mark.skipif(
    sys.platform == "win32", reason="Paths longer than MAX_PATH are not supported"
)
def test_sqlite_driver_with_long_gisbase(long_gisbase_session):
    """The SQLite driver starts and a table with a column can be created"""
    tools = Tools(session=long_gisbase_session)
    tools.v_in_ascii(input=StringIO("1|1\n2|2\n"), output="points")
    tools.v_db_addtable(map="points", columns="value double precision")
    columns = tools.db_columns(table="points", format="json")
    assert columns.json == ["cat", "value"]
