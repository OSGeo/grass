# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test coordinate handling in grass.script.raster_what and vector_what."""

import pytest

import grass.script as gs
from grass.exceptions import CalledModuleError


# With 8,000 points, a single coordinates= argument would exceed 128 KiB.
@pytest.mark.parametrize("repeats", [1, 4000])
def test_raster_what_near_cell_boundary(empty_session, repeats):
    """Query both sides of a cell boundary without rounding onto it."""
    env = empty_session.env
    gs.run_command("g.region", n=2, s=0, e=2, w=0, res=1, env=env)
    gs.run_command("r.mapcalc", expression="grid = 10 * row() + col()", env=env)

    points = [(0.9999999, 1.0000001), (1.0000001, 0.9999999)] * repeats
    result = gs.raster_what("grid", coord=points, env=env)
    assert [item["grid"]["value"] for item in result] == ["11", "22"] * repeats


def test_raster_what_missing_map(empty_session):
    """Report r.what errors even when it returns no output."""
    with pytest.raises(CalledModuleError):
        gs.raster_what("missing_grid", coord=(0.5, 0.5), env=empty_session.env)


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
