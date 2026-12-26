# SPDX-FileCopyrightText: 2026 Minh Dau
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests for db.out.ogr output table names."""

import sqlite3
from contextlib import closing

import pytest

import grass.script as gs


@pytest.mark.parametrize("table", [None, "renamed"])
def test_sqlite_table_name(xy_empty_dataset_session, tmp_path, table):
    env = xy_empty_dataset_session.env
    gs.write_command(
        "v.in.ascii",
        input="-",
        output="samples",
        stdin="1|1|42\n",
        columns="x double precision,y double precision,reading integer",
        env=env,
    )
    database = tmp_path / "export.sqlite"
    gs.run_command(
        "db.out.ogr",
        input="samples",
        format="SQLite",
        output=database,
        table=table,
        env=env,
    )
    name = table or "samples"
    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute(
            "SELECT f_table_name FROM geometry_columns"
        ).fetchall() == [(name,)]
        assert connection.execute(f'SELECT reading FROM "{name}"').fetchall() == [(42,)]
