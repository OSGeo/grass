# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests for the boundary lists of areas and isles

Vect_get_area_boundaries() and Vect_get_isle_boundaries() list the
boundaries of a ring, each with its direction as the sign of its id.
The rings here have hundreds of boundaries.

The C functions are called through ctypes on maps opened with pygrass,
which reads the session from os.environ and from libgis.
"""

import os
from ctypes import byref, c_int
from io import StringIO
from itertools import pairwise

import pytest

import grass.script as gs
from grass.lib import gis as libgis
from grass.lib import vector as libvect
from grass.pygrass.vector import VectorTopo
from grass.tools import Tools

OUTER_PER_SIDE = 100
ISLE_PER_SIDE = 30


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
    # pygrass and the C library read the session from os.environ. Mirror it
    # via monkeypatch so the environment is restored after this module.
    with (
        pytest.MonkeyPatch.context() as monkeypatch,
        gs.setup.init(project, env=os.environ.copy()) as session,
    ):
        for key, value in session.env.items():
            if os.environ.get(key) != value:
                monkeypatch.setenv(key, value)
        # libgis reads the GISRC file once per process, so after an earlier
        # session in the same process it would look for the maps in that
        # project. Set this project in memory and restore the old values.
        gisenv = gs.gisenv(env=session.env)
        keys = ("GISDBASE", "LOCATION_NAME", "MAPSET")
        previous = {key: libgis.G_getenv_nofatal(key) for key in keys}
        for key in keys:
            libgis.G_setenv_nogisrc(key, gisenv[key])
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
        try:
            yield session
        finally:
            for key, value in previous.items():
                if value is not None:
                    libgis.G_setenv_nogisrc(key, value)


@pytest.fixture
def ring_map(session):
    with VectorTopo("ring", mode="r") as vector:
        yield vector.c_mapinfo


@pytest.fixture
def c_list():
    c_list = libvect.Vect_new_list()
    yield c_list
    libvect.Vect_destroy_list(c_list)


def values_of(c_list):
    return [c_list.contents.value[i] for i in range(c_list.contents.n_values)]


def assert_closed_ring(mapinfo, boundaries):
    """Each boundary, in its direction, starts where the previous one ends"""
    ends = []
    for boundary in boundaries:
        node1, node2 = c_int(), c_int()
        libvect.Vect_get_line_nodes(mapinfo, abs(boundary), byref(node1), byref(node2))
        start, end = node1.value, node2.value
        ends.append((start, end) if boundary > 0 else (end, start))
    for (_, previous_end), (start, _) in pairwise([*ends, ends[0]]):
        assert start == previous_end


def test_area_and_isle_boundaries_form_closed_rings(ring_map, c_list) -> None:
    """The signed ids give each boundary's direction along the ring"""
    area = libvect.Vect_find_area(ring_map, 10, 10)
    isle = libvect.Vect_get_area_isle(ring_map, area, 0)
    for get_boundaries, ring, per_side in (
        (libvect.Vect_get_area_boundaries, area, OUTER_PER_SIDE),
        (libvect.Vect_get_isle_boundaries, isle, ISLE_PER_SIDE),
    ):
        assert get_boundaries(ring_map, ring, c_list) == 4 * per_side
        boundaries = values_of(c_list)
        assert len({abs(b) for b in boundaries}) == 4 * per_side
        assert_closed_ring(ring_map, boundaries)
