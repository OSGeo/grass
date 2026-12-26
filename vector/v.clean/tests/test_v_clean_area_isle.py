"""Regression test for breaking boundaries with near-collinear overlaps

A small area's boundary runs collinearly along the outer area's boundary
after overlaying two vector maps. The two edges differ only by a few units
in the last place of the coordinates, so Vect_segment_intersection() must
treat them as collinear and Vect_break_lines() must break both boundaries
at the ends of the overlap. Breaking at those points is the only way to
obtain correct area topology without snapping one boundary to the other.
"""

import os
from pathlib import Path

import pytest

import grass.script as gs

ASCII_FILE = Path(__file__).parent / "area_isle.ascii"


@pytest.fixture
def xy_session(tmp_path):
    """Active session in an XY project"""
    project = tmp_path / "xy_test"
    gs.create_project(project)
    with gs.setup.init(project, env=os.environ.copy()) as session:
        yield session


def get_topology(session, name):
    topology = gs.parse_command("v.info", map=name, flags="t", env=session.env)
    return {key: int(value) for key, value in topology.items()}


def import_area_isle(session):
    gs.run_command(
        "v.in.ascii",
        input=str(ASCII_FILE),
        output="area_isle",
        format="standard",
        flags="n",
        env=session.env,
    )


def test_near_collinear_overlap_is_broken(xy_session):
    """Breaking breaks both boundaries at the ends of the collinear overlap

    This test fails if the segments are not recognized as near-collinear,
    e.g. without the tolerance in the parallel/collinear test of
    Vect_segment_intersection().

    Breaking creates one node at each end of the overlap on both
    boundaries. Removing the then duplicate edge between these nodes yields
    two areas with a shared boundary. The outermost boundary ring, formed
    by the boundaries of both areas, is registered as one unattached
    island, which is what the islands count reports.
    """
    import_area_isle(xy_session)
    gs.run_command(
        "v.clean",
        input="area_isle",
        output="area_isle_clean",
        type="boundary",
        tool="break,rmdupl",
        threshold=[0, 0],
        env=xy_session.env,
    )
    topology = get_topology(xy_session, "area_isle_clean")
    assert topology["boundaries"] == 6
    assert topology["areas"] == 2
    assert topology["centroids"] == 2
    assert topology["islands"] == 1


def test_snapping_does_not_change_topology(xy_session):
    """Snapping resolves the near-collinear overlap without new nodes

    This test documents the current behavior of snapping, it does not test
    the changed intersection code.

    Snapping one boundary to the other within the threshold creates shared
    vertices without creating new nodes. The topology is then the same as
    for the input: two areas, and both closed boundary loops are registered
    as islands, the loop of the small area being attached as island to the
    outer area.
    """
    import_area_isle(xy_session)
    gs.run_command(
        "v.clean",
        input="area_isle",
        output="area_isle_snap",
        type="boundary",
        tool="snap",
        threshold=0.0001,
        env=xy_session.env,
    )
    topology = get_topology(xy_session, "area_isle_snap")
    assert topology["boundaries"] == 4
    assert topology["areas"] == 2
    assert topology["centroids"] == 2
    assert topology["islands"] == 2
