# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later
"""Behavior tests for v.report."""

import math

import pytest

from grass.tools import ToolError, Tools


def test_area_with_table(session):
    """Area report includes attribute columns and area values for all grid cells."""
    tools = Tools(session=session)
    lines = tools.v_report(map="grid", option="area").text.strip().splitlines()

    assert lines[0].split("|") == ["cat", "row", "col", "rown", "coln", "area"]
    assert len(lines) == 5
    for row in lines[1:]:
        fields = row.split("|")
        assert len(fields) == 6
        assert float(fields[-1]) == pytest.approx(2500.0)


def test_area_percent_and_no_header(session):
    """Percent units and -c flag omit the header and compute equal shares."""
    tools = Tools(session=session)
    lines = (
        tools.v_report(
            map="grid",
            option="area",
            units="percent",
            flags="c",
        )
        .text.strip()
        .splitlines()
    )

    assert len(lines) == 4
    assert not lines[0].startswith("cat|")
    for row in lines:
        assert float(row.split("|")[-1]) == pytest.approx(25.0)


def test_points_coor_without_table(session):
    """Coordinate report works on a vector map without an attribute table."""
    tools = Tools(session=session)
    lines = tools.v_report(map="points", option="coor").text.strip().splitlines()

    assert lines[0].split("|") == ["cat", "x", "y", "z"]
    assert len(lines) == 3

    rows = [row.split("|") for row in lines[1:]]
    assert int(rows[0][0]) == 1
    assert float(rows[0][1]) == pytest.approx(10.0)
    assert float(rows[0][2]) == pytest.approx(20.0)
    assert int(rows[1][0]) == 2
    assert float(rows[1][1]) == pytest.approx(30.0)
    assert float(rows[1][2]) == pytest.approx(40.0)


def test_line_length_without_table(session):
    """Length report works on a line map without an attribute table."""
    tools = Tools(session=session)
    lines = tools.v_report(map="line", option="length").text.strip().splitlines()

    assert lines[0].split("|") == ["cat", "length"]
    assert len(lines) == 2
    fields = lines[1].split("|")
    assert int(fields[0]) == 1
    assert float(fields[1]) == pytest.approx(math.sqrt(2.0) * 100.0, rel=1e-6)


def test_missing_vector_map_fails(session):
    """Reporting on a nonexistent vector map raises ToolError."""
    tools = Tools(session=session)
    with pytest.raises(ToolError):
        tools.v_report(map="nonexistent_map", option="area")


def test_missing_key_column_fails(session):
    """Reporting fails cleanly when the connected table lacks the key column."""
    tools = Tools(session=session)
    tools.g_copy(vector=("grid", "grid_bad_key"))
    tools.v_db_connect(
        map="grid_bad_key",
        table="grid_bad_key",
        key="row",
        flags="o",
    )
    tools.db_execute(sql='ALTER TABLE grid_bad_key DROP COLUMN "row"')
    with pytest.raises(ToolError, match="no key column"):
        tools.v_report(map="grid_bad_key", option="area")


@pytest.mark.parametrize(
    ("vector_map", "option"),
    [("grid", "area"), ("points", "coor")],
)
def test_no_resource_warnings_in_subprocess(session, vector_map, option):
    """Subprocess execution emits no ResourceWarning for table or tableless maps."""
    env = {**session.env, "PYTHONWARNINGS": "always::ResourceWarning"}
    tools = Tools(env=env, capture_stderr=True)
    result = tools.v_report(map=vector_map, option=option)
    assert "ResourceWarning" not in (result.stderr or "")
