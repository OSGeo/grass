# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test coordinate handling in grass.script.raster_what and vector_what."""

import pytest

import grass.script as gs


def test_raster_what_near_cell_boundary(empty_session):
    """Query both sides of a cell boundary without rounding onto it."""
    env = empty_session.env
    gs.run_command("g.region", n=2, s=0, e=2, w=0, res=1, env=env)
    gs.run_command("r.mapcalc", expression="grid = 10 * row() + col()", env=env)

    result = gs.raster_what(
        "grid", coord=[(0.9999999, 1.0000001), (1.0000001, 0.9999999)], env=env
    )
    assert [item["grid"]["value"] for item in result] == ["11", "22"]


@pytest.mark.parametrize(
    ("coord", "category"),
    [
        ([(0.5, 0.5)], 2),
        ((0.4999999, 0.5000001), 1),
        ((0.4999999, 0.5000001, 10), 1),
    ],
)
def test_vector_what_nearby_points(empty_session, coord, category):
    """Select the right point when two points round to the same position."""
    env = empty_session.env
    gs.write_command(
        "v.in.ascii",
        input="-",
        output="sites",
        cat=3,
        stdin="0.4999999|0.5000001|1\n0.5|0.5|2\n",
        env=env,
    )

    result = gs.vector_what(
        "sites",
        coord=coord,
        distance=1e-8,
        skip_attributes=True,
        env=env,
    )
    assert result[0]["Category"] == category
