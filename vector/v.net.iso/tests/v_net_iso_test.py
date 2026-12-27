# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests for v.net.iso"""

from io import StringIO

import pytest

from grass.tools import Tools


@pytest.mark.parametrize(
    ("costs", "forward_cost", "lengths"),
    [
        # The isoline is outside of the line
        (100, 1, [10]),
        # The isoline is in the middle of the line
        (1, 2, [5, 5]),
    ],
)
def test_line_reached_from_one_side_only(
    xy_dataset_session, costs, forward_cost, lengths
):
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
    tools.v_db_update(map="net", column="f", value=forward_cost)
    tools.v_db_update(map="net", column="b", value=-1)
    tools.v_net_iso(
        input="net",
        output="iso",
        center_cats=1,
        costs=costs,
        arc_column="f",
        arc_backward_column="b",
    )
    lines = tools.v_to_db(
        map="iso", type="line", option="length", flags="p", format="json"
    )["records"]
    assert [line["length"] for line in lines] == pytest.approx(lengths)
