# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests for v.net.iso"""

from io import StringIO

from grass.tools import Tools


def test_line_reached_from_one_side_only(xy_dataset_session):
    """A one-way line must not overflow the buffer of isoline points"""
    tools = Tools(session=xy_dataset_session)
    # One line and a center (category 1 in layer 2) at its start node
    tools.v_in_ascii(
        input=StringIO("L 2 1\n0 0\n10 0\n1 1\nP 1 1\n0 0\n2 1\n"),
        output="net",
        format="standard",
        flags="n",
    )
    tools.v_db_addtable(map="net", columns="f double, b double")
    tools.v_db_update(map="net", column="f", value=1)
    tools.v_db_update(map="net", column="b", value=-1)
    tools.v_net_iso(
        input="net",
        output="iso",
        center_cats=1,
        costs=100,
        arc_column="f",
        arc_backward_column="b",
    )
    assert tools.v_info(map="iso", format="json")["lines"] == 1
