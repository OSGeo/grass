# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests for the boundary lists of areas and isles

Vect_get_area_boundaries() and Vect_get_isle_boundaries() list the
boundaries of a ring, each with its direction as the sign of its id.
The rings here have hundreds of boundaries.

The C functions are called through ctypes in a separate process. libgis
keeps the session it reads first for the rest of the process, so calling
it here would leave this test's project to the tests that run after it.
"""

import json
import os
import subprocess
import sys
from io import StringIO
from itertools import pairwise
from textwrap import dedent

import pytest

import grass.script as gs
from grass.tools import Tools

OUTER_PER_SIDE = 100
ISLE_PER_SIDE = 30

# Lists the boundaries of the area at (10, 10) and of its isle, each
# boundary with its signed id and the ids of its start and end nodes.
RING_LISTS_CODE = """
    import json
    from ctypes import byref, c_int

    from grass.lib import vector as libvect
    from grass.pygrass.vector import VectorTopo


    def ring(mapinfo, get_boundaries, ring_id):
        c_list = libvect.Vect_new_list()
        count = get_boundaries(mapinfo, ring_id, c_list)
        boundaries = []
        for i in range(c_list.contents.n_values):
            boundary = c_list.contents.value[i]
            node1, node2 = c_int(), c_int()
            libvect.Vect_get_line_nodes(
                mapinfo, abs(boundary), byref(node1), byref(node2)
            )
            boundaries.append((boundary, node1.value, node2.value))
        libvect.Vect_destroy_list(c_list)
        return {"count": count, "boundaries": boundaries}


    with VectorTopo("ring", mode="r") as vector:
        mapinfo = vector.c_mapinfo
        area = libvect.Vect_find_area(mapinfo, 10, 10)
        isle = libvect.Vect_get_area_isle(mapinfo, area, 0)
        print(
            json.dumps(
                {
                    "area": ring(mapinfo, libvect.Vect_get_area_boundaries, area),
                    "isle": ring(mapinfo, libvect.Vect_get_isle_boundaries, isle),
                }
            )
        )
"""


def ring_lines(x1, y1, x2, y2, per_side):
    """Standard ASCII boundaries of a closed square ring of short segments"""
    corners = [(x1, y1), (x1, y2), (x2, y2), (x2, y1), (x1, y1)]
    points = []
    for (ax, ay), (bx, by) in pairwise(corners):
        points.extend(
            (ax + (bx - ax) * i / per_side, ay + (by - ay) * i / per_side)
            for i in range(per_side)
        )
    points.append(points[0])
    return "".join(
        f"B 2\n {ax} {ay}\n {bx} {by}\n" for (ax, ay), (bx, by) in pairwise(points)
    )


@pytest.fixture(scope="module")
def session(tmp_path_factory):
    """Session with a ring map: an area with an isle"""
    project = tmp_path_factory.mktemp("topo_lists") / "xy_test"
    gs.create_project(project)
    with gs.setup.init(project, env=os.environ.copy()) as session:
        tools = Tools(session=session)
        tools.g_region(s=0, n=100, w=0, e=100, res=1)
        ascii_map = (
            ring_lines(0, 0, 100, 100, OUTER_PER_SIDE)
            + ring_lines(40, 40, 60, 60, ISLE_PER_SIDE)
            + "C 1 1\n 10 10\n 1 1\n"
        )
        tools.v_in_ascii(
            input=StringIO(ascii_map), output="ring", format="standard", flags="n"
        )
        yield session


@pytest.fixture(scope="module")
def ring_lists(session, tmp_path_factory):
    """Boundary lists of the ring map, computed in a separate process"""
    script = tmp_path_factory.mktemp("code") / "ring_lists.py"
    script.write_text(dedent(RING_LISTS_CODE))
    result = subprocess.run(
        [sys.executable, os.fspath(script)],
        capture_output=True,
        text=True,
        check=False,
        env=session.env,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@pytest.mark.parametrize(
    ("ring", "per_side"), [("area", OUTER_PER_SIDE), ("isle", ISLE_PER_SIDE)]
)
def test_boundaries_form_closed_ring(ring_lists, ring, per_side) -> None:
    """Each boundary, in the direction of its sign, starts where the
    previous one ends"""
    result = ring_lists[ring]
    boundaries = result["boundaries"]
    assert result["count"] == len(boundaries) == 4 * per_side
    assert len({abs(boundary) for boundary, _, _ in boundaries}) == 4 * per_side
    ends = [
        (start, end) if boundary > 0 else (end, start)
        for boundary, start, end in boundaries
    ]
    for (_, previous_end), (start, _) in pairwise([*ends, ends[0]]):
        assert start == previous_end
