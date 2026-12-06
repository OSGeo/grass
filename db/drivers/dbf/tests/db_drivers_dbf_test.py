# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of the DBF database driver"""

import os
from io import StringIO

import pytest

import grass.script as gs
from grass.tools import Tools


@pytest.fixture(scope="module")
def tools(tmp_path_factory):
    """Tools in a session which uses the DBF driver for attributes"""
    project = tmp_path_factory.mktemp("dbf_driver") / "xy_test"
    gs.create_project(project)
    with (
        gs.setup.init(project, env=os.environ.copy()) as session,
        Tools(session=session) as tools,
    ):
        tools.db_connect(driver="dbf", database="$GISDBASE/$LOCATION_NAME/$MAPSET/dbf/")
        yield tools


def column_types(tools, table):
    columns = tools.db_describe(table=table, format="json").json["columns"]
    return {column["column"]: column["type"] for column in columns}


def test_integer_column_is_integer(tools):
    """An integer column is read back as integer, not as double"""
    tools.db_execute(sql="CREATE TABLE types (i integer, d double precision)")
    assert column_types(tools, "types") == {
        "i": "INTEGER",
        "d": "DOUBLE PRECISION",
    }


def test_integer_limits(tools):
    """The smallest and largest 32-bit values are read back unchanged"""
    tools.db_execute(sql="CREATE TABLE limits (i integer)")
    tools.db_execute(sql="INSERT INTO limits (i) VALUES (-2147483648)")
    tools.db_execute(sql="INSERT INTO limits (i) VALUES (2147483647)")
    result = tools.db_select(sql="SELECT i FROM limits", format="json").json
    assert result["info"]["columns"][0]["sql_type"] == "INTEGER"
    assert [record["i"] for record in result["records"]] == [
        -2147483648,
        2147483647,
    ]


def test_v_db_addtable(tools):
    """A table can be added to a vector map, which checks the type of cat"""
    tools.v_in_ascii(input=StringIO("1|1\n2|2\n"), output="points")
    tools.v_db_addtable(map="points", columns="name varchar(40)")
    assert column_types(tools, "points") == {
        "cat": "INTEGER",
        "name": "CHARACTER",
    }
