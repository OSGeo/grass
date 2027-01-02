# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests for r.stats"""


def test_values_hashing_to_int_min(session_tools):
    """Count cells whose combined values hash to INT_MIN

    -24128801 * 89 - 20359 is INT_MIN, which used to give a negative hash
    table index.
    """
    session_tools.g_region(s=0, n=100, w=0, e=100, res=1)
    session_tools.r_mapcalc(expression="a = if(row() == 1, -24128801, row())")
    session_tools.r_mapcalc(expression="b = if(row() == 1, -20359, col())")
    result = session_tools.r_stats(input="a,b", flags="c", format="json").json
    assert result[0] == {
        "categories": [{"category": -24128801}, {"category": -20359}],
        "count": 100,
    }
    assert sum(item["count"] for item in result) == 10000
