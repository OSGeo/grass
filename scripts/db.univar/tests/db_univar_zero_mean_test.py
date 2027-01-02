"""Tests of db.univar for values with a mean of zero"""

import json
import os

import pytest

import grass.script as gs
from grass.tools import Tools


@pytest.fixture(scope="module")
def session(tmp_path_factory):
    """Session with a table which has columns with a mean of zero"""
    project = tmp_path_factory.mktemp("db_univar") / "test"
    gs.create_project(project)
    with gs.setup.init(project, env=os.environ.copy()) as grass_session:
        tools = Tools(session=grass_session)
        tools.db_connect(flags="c")
        tools.db_execute(
            sql="CREATE TABLE data (zeros INTEGER, mixed DOUBLE PRECISION)"
        )
        for value in (-1, 0, 1):
            tools.db_execute(sql=f"INSERT INTO data VALUES (0, {value})")
        yield grass_session


@pytest.mark.parametrize(
    ("column", "stddev", "coeff_var"),
    [("zeros", 0, "nan"), ("mixed", (2 / 3) ** 0.5, "inf")],
)
def test_shell(session, column, stddev, coeff_var):
    """Check that the undefined coefficient is reported as in r.univar"""
    text = gs.read_command(
        "db.univar", table="data", column=column, format="shell", env=session.env
    )
    result = gs.parse_key_val(text)
    assert float(result["mean"]) == 0
    assert float(result["stddev"]) == pytest.approx(stddev)
    assert result["coeff_var"] == coeff_var


@pytest.mark.parametrize("column", ["zeros", "mixed"])
def test_plain(session, column):
    """Check that all statistics are printed"""
    text = gs.read_command(
        "db.univar", table="data", column=column, format="plain", env=session.env
    )
    assert "Coefficient of variation: " in text
    assert "Sum: 0" in text


@pytest.mark.parametrize("flags", ["", "e"])
@pytest.mark.parametrize("column", ["zeros", "mixed"])
def test_json(session, column, flags):
    """Check that the undefined coefficient is null"""
    text = gs.read_command(
        "db.univar",
        table="data",
        column=column,
        flags=flags,
        format="json",
        env=session.env,
    )
    result = json.loads(text)
    assert result["mean"] == 0
    assert result["coeff_var"] is None
    assert result["sum"] == 0
