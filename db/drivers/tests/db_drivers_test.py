# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of the database drivers through the DBMI protocol

A database driver is a separate program. A tool starts it and exchanges
requests and results with it through the driver's standard input and output
as raw bytes, a number being the 4 bytes of a C int. On Windows, standard
input and output of a program start in text mode, which translates the line
ending bytes 10 and 13 and takes byte 26 (Ctrl-Z) as the end of the input,
so with a number like 10 in a request the tool and the driver would wait for
each other forever. The driver library (lib/db/dbmi_driver/driver.c)
switches both to binary mode, so the bytes go through unchanged.

The tests run the driver programs the same way the tools do, so they check
that exchange, not only the SQL the drivers implement.
"""

import os

import pytest

import grass.script as gs
from grass.tools import Tools

DATABASES = {
    "sqlite": "$GISDBASE/$LOCATION_NAME/$MAPSET/sqlite/sqlite.db",
    "dbf": "$GISDBASE/$LOCATION_NAME/$MAPSET/dbf/",
}

# Line feed, carriage return and Ctrl-Z as numbers. Sent as the number of
# columns and as values, they put the bytes which text mode alters on the
# pipe.
SPECIAL_VALUES = [10, 13, 26]


@pytest.fixture(params=DATABASES)
def tools(request, tmp_path):
    """Tools in a session which uses the given driver for attributes"""
    project = tmp_path / "xy_test"
    gs.create_project(project)
    with (
        gs.setup.init(project, env=os.environ.copy()) as session,
        Tools(session=session) as tools,
    ):
        tools.db_connect(driver=request.param, database=DATABASES[request.param])
        yield tools


@pytest.mark.parametrize("ncols", SPECIAL_VALUES)
def test_wide_table_round_trip(tools, ncols):
    """A table with special byte values and several rows survives a round trip

    The number of columns and the inserted values are the bytes which text
    mode alters. Each call starts its own driver, which the DBF driver ends
    by writing its whole table file anew. That file is binary too (it ends
    with byte 26), so inserting the rows one by one also checks that the
    file comes out intact every time.
    """
    columns = [f"c{i}" for i in range(ncols)]
    tools.db_execute(
        sql=f"CREATE TABLE wide ({', '.join(f'{c} integer' for c in columns)})"
    )
    rows = [[value + i for i in range(ncols)] for value in SPECIAL_VALUES]
    for row in rows:
        tools.db_execute(
            sql=f"INSERT INTO wide ({', '.join(columns)})"
            f" VALUES ({', '.join(str(v) for v in row)})"
        )

    described = tools.db_describe(table="wide", flags="c", format="json").json
    assert [column["name"] for column in described["columns"]] == columns
    assert described["nrows"] == len(rows)

    selected = tools.db_select(sql="SELECT * FROM wide", format="json").json
    assert [list(record.values()) for record in selected["records"]] == rows
