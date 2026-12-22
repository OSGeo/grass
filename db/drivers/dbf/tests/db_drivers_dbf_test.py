# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of the DBF database driver"""

import os
import struct
from io import StringIO
from pathlib import Path

import pytest

import grass.script as gs
from grass.tools import Tools


@pytest.fixture(scope="module")
def session(tmp_path_factory):
    """A session which uses the DBF driver for attributes"""
    project = tmp_path_factory.mktemp("dbf_driver") / "xy_test"
    gs.create_project(project)
    with gs.setup.init(project, env=os.environ.copy()) as session:
        gs.run_command(
            "db.connect",
            driver="dbf",
            database="$GISDBASE/$LOCATION_NAME/$MAPSET/dbf/",
            env=session.env,
        )
        yield session


@pytest.fixture(scope="module")
def tools(session):
    """Tools in the session which uses the DBF driver"""
    with Tools(session=session) as tools:
        yield tools


def column_types(tools, table):
    columns = tools.db_describe(table=table, format="json").json["columns"]
    return {column["column"]: column["type"] for column in columns}


def write_dbf(session, table, fields, records):
    """Write a dBASE III file with numeric fields into the DBF database

    Fields are (name, width, decimals) tuples, and None in records is NULL.
    This stands for a file written by other software than the driver.
    """
    env = gs.gisenv(env=session.env)
    directory = Path(env["GISDBASE"], env["LOCATION_NAME"], env["MAPSET"], "dbf")
    directory.mkdir(exist_ok=True)
    header_length = 32 + 32 * len(fields) + 1
    record_length = 1 + sum(width for _, width, _ in fields)
    header = struct.pack(
        "<BBBBIHH20x", 3, 126, 1, 1, len(records), header_length, record_length
    )
    for name, width, decimals in fields:
        header += struct.pack("<11sc4xBB14x", name.encode(), b"N", width, decimals)
    body = b"".join(
        b" "
        + b"".join(
            ("*" * width if value is None else f"{value:{width}.{decimals}f}").encode()
            for value, (_, width, decimals) in zip(record, fields, strict=True)
        )
        for record in records
    )
    (directory / f"{table}.dbf").write_bytes(header + b"\r" + body + b"\x1a")


def test_integer_column_is_integer(tools):
    """An integer column is read back as integer, not as double"""
    tools.db_execute(sql="CREATE TABLE types (i integer, d double precision)")
    assert column_types(tools, "types") == {
        "i": "INTEGER",
        "d": "DOUBLE PRECISION",
    }


def test_integer_limits(session, tools):
    """The smallest and largest 32-bit values are read back unchanged

    The file is written directly, with the width the driver uses for integer
    columns, because the SQL parser cannot take -2147483648 as a literal on
    all platforms.
    """
    write_dbf(
        session,
        "limits",
        fields=[("i", 11, 0)],
        records=[(-2147483648,), (2147483647,)],
    )
    result = tools.db_select(sql="SELECT i FROM limits", format="json").json
    assert result["info"]["columns"][0]["sql_type"] == "INTEGER"
    assert [record["i"] for record in result["records"]] == [
        -2147483648,
        2147483647,
    ]


def test_values_too_large_for_integer(session, tools):
    """A wide field with a value which does not fit into int is double

    NULL values do not change the type and stay NULL.
    """
    write_dbf(
        session,
        "wide",
        fields=[("n10", 10, 0), ("n11", 11, 0), ("small", 11, 0)],
        records=[
            (1, 1, 1),
            (None, None, None),
            (9999999999, -9999999999, -2147483648),
        ],
    )
    assert column_types(tools, "wide") == {
        "n10": "DOUBLE PRECISION",
        "n11": "DOUBLE PRECISION",
        "small": "INTEGER",
    }
    records = tools.db_select(sql="SELECT * FROM wide", format="json").json["records"]
    assert [tuple(record.values()) for record in records] == [
        (1, 1, 1),
        (None, None, None),
        (9999999999, -9999999999, -2147483648),
    ]


def test_other_numeric_fields_are_double(session, tools):
    """Fields with decimals or wider than integer columns are double"""
    write_dbf(
        session,
        "other",
        fields=[("decimals", 11, 2), ("n12", 12, 0)],
        records=[(1, 1), (-2, 2)],
    )
    assert column_types(tools, "other") == {
        "decimals": "DOUBLE PRECISION",
        "n12": "DOUBLE PRECISION",
    }


def test_v_db_addtable(tools):
    """A table can be added to a vector map, which checks the type of cat"""
    tools.v_in_ascii(input=StringIO("1|1\n2|2\n"), output="points")
    tools.v_db_addtable(map="points", columns="name varchar(40)")
    assert column_types(tools, "points") == {
        "cat": "INTEGER",
        "name": "CHARACTER",
    }
