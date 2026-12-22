# SPDX-License-Identifier: GPL-2.0-or-later
"""Tests of v.to.rast"""

import io

import numpy as np
import pytest

from grass.tools import Tools

POINTS = """\
1.5|1.5|3
5.5|5.5|7
8.5|2.5|12
"""


@pytest.fixture
def tools(xy_dataset_session):
    """Tools with three points whose categories are 3, 7 and 12"""
    tools = Tools(session=xy_dataset_session)
    tools.g_region(n=10, s=0, w=0, e=10, res=1)
    tools.v_in_ascii(
        input=io.StringIO(POINTS), output="points", format="point", cat=3, flags="t"
    )
    return tools


def test_categories_count_up_to_the_highest_category(tools):
    """use=cat reports the highest category as the number of categories"""
    tools.v_to_rast(input="points", output="raster", type="point", use="cat")
    info = tools.r_info(map="raster", format="json")
    assert info["max"] == 12
    assert info["ncats"] == 12


def test_categories_have_no_labels(tools):
    """use=cat still writes no per-category labels"""
    tools.v_to_rast(input="points", output="raster", type="point", use="cat")
    assert tools.r_category(map="raster", cats="3,7,12", separator="pipe").text == (
        "3|\n7|\n12|"
    )


def test_dense_flag_leaves_points_in_their_cells(tools):
    """-d densifies only lines, so points get the same cells as without it"""
    plain = tools.v_to_rast(input="points", output=np.array, type="point", use="cat")
    dense = tools.v_to_rast(
        input="points", output=np.array, type="point", use="cat", flags="d"
    )
    assert np.count_nonzero(plain) == 3
    np.testing.assert_array_equal(dense, plain)


def test_dense_flag_draws_no_points_outside_region(tools):
    """Points less than a cell west and north of the region set no cells with -d"""
    tools.v_in_ascii(
        input=io.StringIO("-0.4|5.5|1\n5.5|10.4|2\n"),
        output="outside",
        format="point",
        cat=3,
        flags="t",
    )
    dense = tools.v_to_rast(
        input="outside", output=np.array, type="point", use="cat", flags="d"
    )
    assert not dense.any()


def test_dense_flag_draws_point_once_in_raster_written_in_passes(tools):
    """A point in the last row of one pass is not repeated in the next pass"""
    # With memory=1, 500 columns of CELL give 419 rows in a pass.
    tools.g_region(n=500, s=0, w=0, e=500, res=1)
    tools.v_in_ascii(
        input=io.StringIO("250.5|81.5|5\n"),
        output="point",
        format="point",
        cat=3,
        flags="t",
    )
    dense = tools.v_to_rast(
        input="point", output=np.array, type="point", use="cat", flags="d", memory=1
    )
    assert np.argwhere(dense).tolist() == [[418, 250]]
