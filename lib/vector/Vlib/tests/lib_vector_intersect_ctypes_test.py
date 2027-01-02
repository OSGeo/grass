"""Tests for the parallel/collinear handling in Vect_segment_intersection()

Two segments may run collinearly along each other with their coordinates
differing by only a few units in the last place, e.g. when a boundary is
broken at computed intersection points. Such segments must be treated as
collinear and broken at the ends of the overlap, otherwise no intersection
is reported at all and e.g. v.clean cannot resolve the overlap.
"""

import ctypes
import multiprocessing
import os
import sys

import pytest

import grass.lib.vector as libvect
import grass.script as gs


@pytest.fixture(scope="module")
def xy_session(tmp_path_factory):
    """Session environment of an XY project

    Vect_segment_intersection() requires an active session for its debug
    messages. It is called in a forked child process with this environment
    so that the C libraries are initialized only in the child: they cache
    their environment on first use, and if that happened in the test
    process itself, all later tests running in the same process would be
    bound to this temporary session.
    """
    project = tmp_path_factory.mktemp("xy_intersect") / "xy_test"
    gs.create_project(project)
    with gs.setup.init(project, env=os.environ.copy()) as session:
        # create the temporal database so that temporal tests running in the
        # same process afterwards do not fail on a missing connection
        gs.run_command("t.connect", flags="c", env=session.env)
        global _session_env
        _session_env = session.env
        yield session


_session_env = None


# two segments which run collinearly along each other, but their coordinates
# differ by a few units in the last place; taken from
# vector/v.clean/tests/area_isle.ascii
NEAR_COLLINEAR_A = (394611.2, 5702705.8, 394608.4, 5702715.4)
NEAR_COLLINEAR_B = (
    394610.962416767317336,
    5702706.614571083337069,
    394608.457320938527118,
    5702715.203471068292856,
)


def _segment_intersection_worker(conn, args):
    """Call Vect_segment_intersection() in the forked child process"""
    os.environ.clear()
    os.environ.update(_session_env)
    ret, x1, y1, x2, y2 = _segment_intersection_direct(*args)
    conn.send((ret, x1, y1, x2, y2))
    conn.close()


def _segment_intersection_direct(ax1, ay1, ax2, ay2, bx1, by1, bx2, by2):
    """Call Vect_segment_intersection() with 2D segments"""
    x1 = ctypes.c_double()
    y1 = ctypes.c_double()
    z1 = ctypes.c_double()
    x2 = ctypes.c_double()
    y2 = ctypes.c_double()
    z2 = ctypes.c_double()
    ret = libvect.Vect_segment_intersection(
        ax1,
        ay1,
        0,
        ax2,
        ay2,
        0,
        bx1,
        by1,
        0,
        bx2,
        by2,
        0,
        ctypes.byref(x1),
        ctypes.byref(y1),
        ctypes.byref(z1),
        ctypes.byref(x2),
        ctypes.byref(y2),
        ctypes.byref(z2),
        0,
    )
    return ret, x1.value, y1.value, x2.value, y2.value


def segment_intersection(ax1, ay1, ax2, ay2, bx1, by1, bx2, by2):
    """Call Vect_segment_intersection() with 2D segments in a child process

    The C libraries are initialized only in the forked child process, see
    the xy_session fixture.
    """
    ctx = multiprocessing.get_context("fork")
    parent_conn, child_conn = ctx.Pipe(duplex=False)
    process = ctx.Process(
        target=_segment_intersection_worker,
        args=(child_conn, (ax1, ay1, ax2, ay2, bx1, by1, bx2, by2)),
    )
    process.start()
    child_conn.close()
    ret, x1, y1, x2, y2 = parent_conn.recv()
    process.join()
    return ret, x1, y1, x2, y2


@pytest.mark.skipif(
    sys.platform.startswith("win"), reason="No context for 'fork' on Windows."
)
def test_near_collinear_overlap(xy_session):
    """Near-collinear overlapping segments are treated as collinear

    The reported break points are the endpoints of b. Without the tolerance
    in the parallel/collinear test, the few units in the last place of
    difference made the segments appear as not parallel and no intersection
    was reported at all.
    """
    ret, x1, y1, x2, y2 = segment_intersection(*NEAR_COLLINEAR_A, *NEAR_COLLINEAR_B)
    assert ret == 3  # a contains b
    assert x1 == NEAR_COLLINEAR_B[2]
    assert y1 == NEAR_COLLINEAR_B[3]
    assert x2 == NEAR_COLLINEAR_B[0]
    assert y2 == NEAR_COLLINEAR_B[1]


@pytest.mark.skipif(
    sys.platform.startswith("win"), reason="No context for 'fork' on Windows."
)
def test_exact_collinear_overlap(xy_session):
    """Exactly collinear overlapping segments still report the overlap"""
    ret, x1, y1, x2, y2 = segment_intersection(1, 1, 5, 5, 2, 2, 3, 3)
    assert ret == 3  # a contains b
    assert (x1, y1, x2, y2) == (2, 2, 3, 3)


@pytest.mark.skipif(
    sys.platform.startswith("win"), reason="No context for 'fork' on Windows."
)
def test_parallel_distinct(xy_session):
    """Parallel segments at a real distance do not intersect"""
    # same line as in test_near_collinear_overlap, shifted by 1e-3
    # perpendicular to the segment, about 50 times the tolerance for
    # parallel/collinear segments at these coordinates
    ret, x1, y1, x2, y2 = segment_intersection(
        *NEAR_COLLINEAR_A,
        394608.40095972,
        5702715.40027992,
        394611.20095972,
        5702705.80027992,
    )
    assert ret == 0


@pytest.mark.skipif(
    sys.platform.startswith("win"), reason="No context for 'fork' on Windows."
)
def test_near_collinear_overlap_negative_coordinates(xy_session):
    """Near-collinear detection works for negative coordinates too

    Mirrored version of test_near_collinear_overlap. The tolerance is based
    on the maximum of the absolute coordinate values, not on the absolute
    value of the maximum coordinate.
    """
    ret, x1, y1, x2, y2 = segment_intersection(
        -NEAR_COLLINEAR_A[0],
        -NEAR_COLLINEAR_A[1],
        -NEAR_COLLINEAR_A[2],
        -NEAR_COLLINEAR_A[3],
        -NEAR_COLLINEAR_B[0],
        -NEAR_COLLINEAR_B[1],
        -NEAR_COLLINEAR_B[2],
        -NEAR_COLLINEAR_B[3],
    )
    assert ret == 3  # a contains b
    assert x1 == -NEAR_COLLINEAR_B[0]
    assert y1 == -NEAR_COLLINEAR_B[1]
    assert x2 == -NEAR_COLLINEAR_B[2]
    assert y2 == -NEAR_COLLINEAR_B[3]


@pytest.mark.skipif(
    sys.platform.startswith("win"), reason="No context for 'fork' on Windows."
)
def test_near_collinear_overlap_mixed_coordinate_magnitudes(xy_session):
    """Collinear detection uses the maximum absolute coordinate value

    The tolerance is derived from the largest absolute coordinate of all
    endpoints. This pair mixes large and small coordinate magnitudes:
    without taking absolute values before the maximum, the largest
    coordinate would be 10 and the tolerance about 1e-11, wrongly reporting
    the near-collinear pair as parallel.
    """
    ret, x1, y1, x2, y2 = segment_intersection(
        -1e7, -1.0, 10.0, 1.0, -1e7, -0.9999999, 10.0, 1.0000001
    )
    assert ret == 3  # a contains b
    assert x1 == -1e7
    assert y1 == -0.9999999
    assert x2 == 10.0
    assert y2 == 1.0000001


@pytest.mark.skipif(
    sys.platform.startswith("win"), reason="No context for 'fork' on Windows."
)
def test_overlap_beyond_segment_end(xy_session):
    """An overlap extending a bit beyond a's endpoint is still found

    The second segment extends the first one by 1e-8 along the same line, a
    deviation far below the tolerance for parallel/collinear segments. Small
    coordinates are used because at large coordinate magnitudes, rounding of
    the coordinates themselves perturbs the segment directions by more than
    the parallelism tolerance.
    """
    ret, x1, y1, x2, y2 = segment_intersection(
        0, 0, 10, 6, 0, 0, 10.00000001, 6.000000006
    )
    assert ret == 4  # b contains a
    # the break points are the endpoints of a
    assert (x1, y1, x2, y2) == (0, 0, 10, 6)


@pytest.mark.skipif(
    sys.platform.startswith("win"), reason="No context for 'fork' on Windows."
)
def test_thin_real_crossing(xy_session):
    """A crossing at a small but real angle is still reported"""
    ret, x1, y1, x2, y2 = segment_intersection(0, 0, 10, 0.0001, 5, -1, 5, 1)
    assert ret == 1
    assert x1 == pytest.approx(5)
    assert y1 == pytest.approx(5e-05)
