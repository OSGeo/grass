# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of transaction statements with the DBF database driver"""

import os
from io import StringIO

import pytest

import grass.script as gs
from grass.tools import ToolError, Tools


@pytest.fixture(scope="module")
def tools(tmp_path_factory):
    """Tools in a session which uses the DBF driver for attributes"""
    project = tmp_path_factory.mktemp("dbf_transaction") / "xy_test"
    gs.create_project(project)
    with (
        gs.setup.init(project, env=os.environ.copy()) as session,
        Tools(session=session) as tools,
    ):
        tools.db_connect(driver="dbf", database="$GISDBASE/$LOCATION_NAME/$MAPSET/dbf/")
        yield tools


@pytest.mark.parametrize(
    "statement",
    [
        "BEGIN",
        "BEGIN TRANSACTION",
        "COMMIT",
        "COMMIT TRANSACTION",
        "END",
        "END TRANSACTION",
        "begin transaction",
        "  End \t Transaction ;",
    ],
)
def test_statement_is_accepted(tools, statement):
    tools.db_execute(sql=statement)


@pytest.mark.parametrize(
    "statement", ["ROLLBACK", "BEGIN WORK", "BEGIN TRANSACTIONS", "BEGINS"]
)
def test_statement_is_rejected(tools, statement):
    """ROLLBACK cannot undo changes and other statements are still parsed"""
    with pytest.raises(ToolError):
        tools.db_execute(sql=statement)


def test_statements_in_transaction_are_executed(tools):
    """Statements between the start and end of a transaction take effect"""
    tools.db_execute(sql="CREATE TABLE numbers (i integer)")
    tools.db_execute(
        input=StringIO(
            "BEGIN TRANSACTION\n"
            "INSERT INTO numbers (i) VALUES (1);\n"
            "INSERT INTO numbers (i) VALUES (2);\n"
            "END TRANSACTION\n"
        )
    )
    result = tools.db_select(sql="SELECT i FROM numbers", format="json").json
    assert [record["i"] for record in result["records"]] == [1, 2]
