# SPDX-FileCopyrightText: 2026 Vaclav Petras
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of v.perturb on generated points"""

import io

import pytest

from grass.tools import ToolError, Tools

POINTS = """\
10|20
30|40
50|60
70|80
"""
POINTS_3D = """\
10|20|5
30|40|6
50|60|7
70|80|8
"""
MAXIMUM = 5
MINIMUM = 3


@pytest.fixture
def session(xy_dataset_session):
    """Session in an XY project with 2D and 3D points without attributes"""
    tools = Tools(session=xy_dataset_session)
    tools.v_in_ascii(input=io.StringIO(POINTS), output="points", flags="t")
    tools.v_in_ascii(input=io.StringIO(POINTS_3D), output="points_3d", z=3, flags="zt")
    return xy_dataset_session


def coordinates(tools, name):
    """Return point coordinates as a list of lists without the category"""
    text = tools.v_out_ascii(
        input=name, format="point", precision=17, separator="comma"
    ).text
    return [[float(value) for value in line.split(",")[:-1]] for line in text.split()]


def shifts(tools, original, perturbed):
    """Return shifts in x and y as a list of pairs"""
    return [
        (new[0] - old[0], new[1] - old[1])
        for old, new in zip(
            coordinates(tools, original), coordinates(tools, perturbed), strict=True
        )
    ]


def test_attributes_preserved(session):
    """The output has an unchanged copy of the attribute table"""
    tools = Tools(session=session)
    # The table is added here to have only the attribute columns in it,
    # without the coordinates v.in.ascii would store there.
    tools.v_db_addtable(map="points", columns="label varchar(20), value integer")
    tools.v_db_update(map="points", column="label", query_column="'point ' || cat")
    tools.v_db_update(map="points", column="value", query_column="cat * 11")
    tools.v_perturb(input="points", output="perturbed", parameters=MAXIMUM, seed=1)

    original = tools.v_db_select(map="points", format="json")
    perturbed = tools.v_db_select(map="perturbed", format="json")
    assert perturbed["info"] == original["info"]
    assert [
        (record["cat"], record["label"], record["value"])
        for record in perturbed["records"]
    ] == [
        (1, "point 1", 11),
        (2, "point 2", 22),
        (3, "point 3", 33),
        (4, "point 4", 44),
    ]


def test_2d_points(session):
    """The output of 2D input is 2D and has all the points"""
    tools = Tools(session=session)
    assert not tools.v_info(map="points", flags="t", format="json")["map3d"]
    tools.v_perturb(input="points", output="perturbed", parameters=MAXIMUM, seed=1)

    topology = tools.v_info(map="perturbed", flags="t", format="json")
    assert not topology["map3d"]
    assert topology["points"] == len(POINTS.splitlines())


def test_3d_points_keep_z(session):
    """The output of 3D input is 3D and has the original z coordinates"""
    tools = Tools(session=session)
    assert tools.v_info(map="points_3d", flags="t", format="json")["map3d"]
    tools.v_perturb(input="points_3d", output="perturbed", parameters=MAXIMUM, seed=1)

    assert tools.v_info(map="perturbed", flags="t", format="json")["map3d"]
    original = coordinates(tools, "points_3d")
    perturbed = coordinates(tools, "perturbed")
    assert [point[2] for point in perturbed] == [point[2] for point in original]
    assert [point[:2] for point in perturbed] != [point[:2] for point in original]


def test_uniform_shift_within_maximum(session):
    """Each point moves in x and y by no more than the maximum

    That no shift is exactly zero holds for this seed.
    """
    tools = Tools(session=session)
    tools.v_perturb(input="points", output="perturbed", parameters=MAXIMUM, seed=1)

    for x_shift, y_shift in shifts(tools, "points", "perturbed"):
        assert 0 < abs(x_shift) <= MAXIMUM
        assert 0 < abs(y_shift) <= MAXIMUM


def test_uniform_shifts_of_many_points(session):
    """Shifts of many points use the whole range and are centered on zero

    The tool draws random numbers for 400 points at a time, so 1000 points
    need more than one draw. The limits for the largest shifts and for the
    mean are loose, so they do not depend on the seed in practice.
    """
    npoints = 1000
    tools = Tools(session=session)
    tools.g_region(s=0, n=100, w=0, e=100, res=1)
    tools.v_random(output="many_points", npoints=npoints, seed=1)
    tools.v_perturb(input="many_points", output="perturbed", parameters=MAXIMUM, seed=1)

    point_shifts = shifts(tools, "many_points", "perturbed")
    assert len(set(point_shifts)) == npoints
    for axis_shifts in zip(*point_shifts, strict=True):
        assert -MAXIMUM <= min(axis_shifts) < -0.9 * MAXIMUM
        assert 0.9 * MAXIMUM < max(axis_shifts) <= MAXIMUM
        assert abs(sum(axis_shifts) / npoints) < 0.1 * MAXIMUM


def test_uniform_shift_with_minimum(session):
    """Points move by at least the minimum in x or y, not into a ring as documented"""
    tools = Tools(session=session)
    tools.v_perturb(
        input="points",
        output="perturbed",
        parameters=MAXIMUM,
        minimum=MINIMUM,
        seed=1,
    )

    for x_shift, y_shift in shifts(tools, "points", "perturbed"):
        assert MINIMUM <= max(abs(x_shift), abs(y_shift)) <= MAXIMUM


def test_normal_shift_around_mean(session):
    """Each point moves by the mean give or take 10 standard deviations

    The limit is wide enough to hold for any seed. It shows that the mean
    and the size of the standard deviation are used, not that the shifts
    are normally distributed.
    """
    mean = 100
    # A deviation of 1 would give the same shifts when it is not used.
    deviation = 0.01
    tools = Tools(session=session)
    tools.v_perturb(
        input="points",
        output="perturbed",
        distribution="normal",
        parameters=[mean, deviation],
        seed=1,
    )

    point_shifts = shifts(tools, "points", "perturbed")
    for x_shift, y_shift in point_shifts:
        assert abs(x_shift - mean) < 10 * deviation
        assert abs(y_shift - mean) < 10 * deviation
    # A constant shift by the mean would pass the limits.
    assert len(set(point_shifts)) == len(point_shifts)


def test_seed_determines_result(session):
    """The same seed gives the same points and another seed other points"""
    tools = Tools(session=session)
    tools.v_perturb(input="points", output="first", parameters=MAXIMUM, seed=1)
    tools.v_perturb(input="points", output="repeated", parameters=MAXIMUM, seed=1)
    tools.v_perturb(input="points", output="other", parameters=MAXIMUM, seed=2)

    first = coordinates(tools, "first")
    assert coordinates(tools, "repeated") == first
    assert coordinates(tools, "other") != first


def test_zero_maximum_refused(session):
    """A zero maximum of the uniform distribution is an error"""
    tools = Tools(session=session)
    with pytest.raises(ToolError):
        tools.v_perturb(input="points", output="perturbed", parameters=0, seed=1)
