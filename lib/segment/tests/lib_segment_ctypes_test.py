"""Tests for the segment library ctypes bindings

lib/segment stores a large matrix of fixed-size values in a file, cut into
segments of srows by scols values, and keeps only the most recently used
segments in memory. Segment_open() sets this up in one call. Alternatively
Segment_format() and Segment_init() do it on a file descriptor the caller
opened. When nseg is large enough to hold every segment, Segment_open() skips
the file and keeps the whole matrix in memory instead.

The library never touches a project, mapset or raster, so no GRASS session is
needed. Its G_debug() and G_warning() calls still need the help of the
fixtures in conftest.py when there is no session.

Each test except the layout check checks something the library's own
documentation states, in the doc comments of lib/segment/*.c and in
lib/segment/segmentlib.dox. The cells hold values derived from their
(row, col) position, so a cell stored in the wrong place is caught as well as
a lost one.

Some behavior is intentionally not exercised, because it crashes, corrupts
memory, or returns something other than the documentation says:

- Segment_open() computes the number of segments before it validates its
  parameters: a zero srows or scols divides by zero and other non-positive
  values can return 1 instead of -3, so the illegal-parameter test uses the
  length.
- Segment_release() on a segment kept entirely in memory dereferences NULL.
- Segment_get() and Segment_put() do not check the row and column against
  the matrix.
- A failed seek while paging ends in G_fatal_error().
"""

from ctypes import byref, create_string_buffer
from typing import NamedTuple

import pytest

import grass.lib.segment as libsegment

pytestmark = pytest.mark.usefixtures(
    "libgis_without_session", "silenced_grass_messages"
)


class Layout(NamedTuple):
    """A matrix, the segments it is cut into and the path setup.c should pick"""

    nrows: int
    ncols: int
    srows: int
    scols: int
    length: int
    fast_address: bool
    fast_seek: bool

    @property
    def geometry(self):
        """The first five fields, in the order Segment_open() takes them"""
        return self[:5]

    @property
    def total_segments(self):
        return -(-self.nrows // self.srows) * -(-self.ncols // self.scols)


# The address calculation is a shift and a mask when srows and scols are
# powers of two, and a division otherwise. Seeking takes a further shortcut
# when the length is a power of two too. A matrix whose sides are not
# multiples of the segment sides ends in segments that are only partly used.
# SMALL is the layout for the tests that are not about the shape of the
# matrix.
SMALL = Layout(8, 8, 4, 4, 4, fast_address=True, fast_seek=True)
LAYOUTS = [
    pytest.param(SMALL, id="fast-address-and-seek"),
    pytest.param(Layout(8, 8, 4, 4, 3, True, False), id="fast-address-only"),
    pytest.param(Layout(9, 10, 3, 5, 4, False, False), id="slow-srows-and-scols"),
    pytest.param(Layout(9, 8, 3, 4, 4, False, False), id="slow-srows-only"),
    pytest.param(Layout(8, 9, 4, 3, 4, False, False), id="slow-scols-only"),
    pytest.param(Layout(7, 10, 4, 4, 4, True, True), id="ragged-fast"),
    pytest.param(Layout(7, 11, 3, 5, 4, False, False), id="ragged-slow"),
]

with_each_layout = pytest.mark.parametrize("layout", LAYOUTS)
in_each_mode = pytest.mark.parametrize("mode", ["disk", "memory"])


def nseg_for(layout, mode):
    """The nseg that makes Segment_open() page to a file or not

    The whole matrix is kept in memory once nseg reaches the number of
    segments. One less than that is the largest nseg that still pages.
    """
    return layout.total_segments if mode == "memory" else layout.total_segments - 1


def cell(row, col, length):
    """The value stored at (row, col): unique for each cell

    The first two bytes are the row and the column, each plus one, and the
    rest vary with both. No byte is zero, so a copy that stops one byte short
    or skips a byte reads back differently from what was stored, instead of
    matching the zeros of a buffer that was never written. Needs a length of
    at least 2 and a matrix smaller than 255 rows and columns.
    """
    filler = [1 + (row * 13 + col * 7 + i) % 255 for i in range(2, length)]
    return bytes([row + 1, col + 1, *filler])


def positions(layout):
    return [(row, col) for row in range(layout.nrows) for col in range(layout.ncols)]


def expected_cells(layout):
    return {(row, col): cell(row, col, layout.length) for row, col in positions(layout)}


def expected_rows(layout):
    return [
        b"".join(cell(row, col, layout.length) for col in range(layout.ncols))
        for row in range(layout.nrows)
    ]


def put_all(seg, layout):
    for row, col in positions(layout):
        value = cell(row, col, layout.length)
        assert libsegment.Segment_put(byref(seg), value, row, col) == 1


def get_all(seg, layout):
    """Every cell as Segment_get() returns it, keyed by (row, col)"""
    cells = {}
    for row, col in positions(layout):
        buf = create_string_buffer(layout.length)
        assert libsegment.Segment_get(byref(seg), buf, row, col) == 1
        cells[row, col] = buf.raw
    return cells


def get_rows(seg, layout):
    """Every row as Segment_get_row() returns it"""
    rows = []
    for row in range(layout.nrows):
        buf = create_string_buffer(layout.ncols * layout.length)
        assert libsegment.Segment_get_row(byref(seg), buf, row) == 1
        rows.append(buf.raw)
    return rows


@in_each_mode
@with_each_layout
def test_every_cell_put_is_read_back_unchanged(
    open_segment, tmp_path, layout, mode
) -> None:
    """Segment_put() and Segment_get() are documented as random write and read
    access to the matrix, whether Segment_open() pages it to a file or keeps
    it in memory"""
    seg = open_segment(tmp_path / "segment", *layout.geometry, nseg_for(layout, mode))

    put_all(seg, layout)

    assert get_all(seg, layout) == expected_cells(layout)


@with_each_layout
def test_values_survive_being_paged_out_and_back_in(
    open_segment, tmp_path, layout
) -> None:
    """Segment_put() leaves the value in memory until its segment is paged
    out. With a single slot every access to another segment does that, so by
    the end of the writing all but the last segment touched are only in the
    file"""
    seg = open_segment(tmp_path / "segment", *layout.geometry, 1)

    put_all(seg, layout)

    assert get_all(seg, layout) == expected_cells(layout)


@with_each_layout
def test_layouts_select_the_intended_addressing_path(
    open_segment, tmp_path, layout
) -> None:
    """The layouts above only cover each path of the address and seek code if
    setup.c really picks the path each one is named for. A failure here means
    they no longer cover the paths they are meant to, not that the documented
    contract broke: segmentlib.dox mentions the power-of-two fast paths, but
    the fields read here are internals of the struct, and spill is not
    documented at all"""
    seg = open_segment(tmp_path / "segment", *layout.geometry, 1)

    assert bool(seg.fast_adrs) == layout.fast_address
    assert bool(seg.fast_seek) == layout.fast_seek
    assert seg.spill == layout.ncols % layout.scols


def test_open_without_a_file_name_fails(open_segment) -> None:
    """Paging to a file needs a name for it, and nseg=1 selects that here"""
    seg = open_segment(None, *SMALL.geometry, 1, expect=-1)

    assert libsegment.Segment_close(byref(seg)) == -1  # Nothing was opened.


def test_open_refuses_a_file_that_already_exists(open_segment, tmp_path) -> None:
    """Segment_open() creates the file anew, so a name that is taken is
    refused and what is there is left alone"""
    path = tmp_path / "segment"
    path.write_bytes(b"keep me")

    open_segment(path, *SMALL.geometry, 1, expect=-1)

    assert path.read_bytes() == b"keep me"


@pytest.mark.parametrize("length", [0, -4], ids=["zero-length", "negative-length"])
def test_open_with_an_illegal_length_fails_and_leaves_no_file(
    open_segment, tmp_path, length
) -> None:
    """Segment_open() creates the file before it validates the length, so a
    failure has to remove it again. Of the parameters, the length is the one
    that reaches -3 for this shape, see the module docstring"""
    path = tmp_path / "segment"

    open_segment(path, 8, 8, 4, 4, length, 1, expect=-3)

    assert not path.exists()


def test_close_deletes_the_segment_file(open_segment, tmp_path) -> None:
    path = tmp_path / "segment"
    seg = open_segment(path, *SMALL.geometry, 1)
    assert path.exists()

    assert libsegment.Segment_close(byref(seg)) == 1

    assert not path.exists()


@in_each_mode
def test_closing_a_segment_a_second_time_reports_it_is_not_open(
    open_segment, tmp_path, mode
) -> None:
    """Segment_close() is documented to return -1 for a SEGMENT that is not
    open, which one that was just closed is no longer"""
    seg = open_segment(tmp_path / "segment", *SMALL.geometry, nseg_for(SMALL, mode))

    assert libsegment.Segment_close(byref(seg)) == 1
    assert libsegment.Segment_close(byref(seg)) == -1


def test_closing_a_segment_that_was_never_opened_fails() -> None:
    assert libsegment.Segment_close(byref(libsegment.SEGMENT())) == -1


@in_each_mode
@with_each_layout
def test_put_row_then_get_row_round_trips_whole_rows(
    open_segment, tmp_path, layout, mode
) -> None:
    """Segment_put_row() and Segment_get_row() move ncols*len bytes. When the
    matrix does not divide evenly into segments, the end of each row is only
    part of a segment's row"""
    seg = open_segment(tmp_path / "segment", *layout.geometry, nseg_for(layout, mode))
    for row, value in enumerate(expected_rows(layout)):
        assert libsegment.Segment_put_row(byref(seg), value, row) == 1

    # Documented as required before the first Segment_get_row().
    assert libsegment.Segment_flush(byref(seg)) == 0

    assert get_rows(seg, layout) == expected_rows(layout)


@in_each_mode
@with_each_layout
def test_get_row_returns_the_values_put_once_flushed(
    open_segment, tmp_path, layout, mode
) -> None:
    """Segment_put() only leaves the value in a segment in memory. Segment_flush()
    is documented as the call that writes it out before the first
    Segment_get_row(), and as always returning 0, even when the whole matrix
    is in memory and there is nothing to write"""
    seg = open_segment(tmp_path / "segment", *layout.geometry, nseg_for(layout, mode))
    put_all(seg, layout)

    assert libsegment.Segment_flush(byref(seg)) == 0

    assert get_rows(seg, layout) == expected_rows(layout)


@with_each_layout
def test_formatted_file_reads_as_zeros_and_stores_values(
    make_segment_fd, layout
) -> None:
    """The low-level path: Segment_format(), Segment_init(), Segment_release()

    The file is first filled with non-zero bytes, because a fresh file reads
    as zeros even when nothing filled it, e.g. after Segment_format_nofill().
    """
    size = layout.total_segments * layout.srows * layout.scols * layout.length
    fd = make_segment_fd(b"\xff" * (size + 64))  # The extra bytes are for the header.
    assert libsegment.Segment_format(fd, *layout.geometry) == 1
    seg = libsegment.SEGMENT()
    # Fewer slots than segments, so that reading and writing the cells pages.
    assert libsegment.Segment_init(byref(seg), fd, 2) == 1

    try:
        zeros = {position: bytes(layout.length) for position in positions(layout)}
        assert get_all(seg, layout) == zeros

        put_all(seg, layout)

        assert get_all(seg, layout) == expected_cells(layout)
    finally:
        released = libsegment.Segment_release(byref(seg))
    assert released == 1


@pytest.mark.parametrize("function", ["Segment_format", "Segment_format_nofill"])
@pytest.mark.parametrize("parameter", ["nrows", "ncols", "srows", "scols", "length"])
@pytest.mark.parametrize("value", [0, -1])
def test_format_rejects_a_parameter_that_is_not_positive(
    make_segment_fd, function, parameter, value
) -> None:
    legal = {"nrows": 8, "ncols": 8, "srows": 4, "scols": 4, "length": 4}
    geometry = [value if name == parameter else legal[name] for name in legal]

    assert getattr(libsegment, function)(make_segment_fd(), *geometry) == -3


@pytest.mark.parametrize(
    "contents", [b"", b"\x01\x02\x03"], ids=["empty", "shorter-than-a-header"]
)
def test_init_fails_on_a_file_without_a_segment_header(
    make_segment_fd, contents
) -> None:
    """The SEGMENT starts out with plausible parameters, as one that was used
    before would. With all-zero ones, a header that is never read would still
    be rejected, only by accident, because zero parameters look illegal"""
    fd = make_segment_fd(contents)
    seg = libsegment.SEGMENT(nrows=8, ncols=8, srows=4, scols=4, len=4)

    try:
        assert libsegment.Segment_init(byref(seg), fd, 1) == -1
    finally:
        libsegment.Segment_release(byref(seg))


def test_release_of_a_segment_that_was_never_opened_fails() -> None:
    assert libsegment.Segment_release(byref(libsegment.SEGMENT())) == -1


def test_releasing_a_segment_a_second_time_reports_it_is_not_open(
    make_segment_fd,
) -> None:
    fd = make_segment_fd()
    seg = libsegment.SEGMENT()
    assert libsegment.Segment_format(fd, *SMALL.geometry) == 1
    assert libsegment.Segment_init(byref(seg), fd, 1) == 1

    first = libsegment.Segment_release(byref(seg))
    second = libsegment.Segment_release(byref(seg))

    assert (first, second) == (1, -1)
