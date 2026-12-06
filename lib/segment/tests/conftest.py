import ctypes.util
import os
import sys
from ctypes import CFUNCTYPE, byref, c_int

import pytest

import grass.lib.gis as libgis
import grass.lib.segment as libsegment

# The callback G_set_error_routine() takes: it is given the message and
# whether it is fatal, and returns an int that libgis ignores.
ERROR_ROUTINE = CFUNCTYPE(libgis.UNCHECKED(c_int), libgis.String, c_int)


@pytest.fixture
def silenced_grass_messages():
    """Route G_warning() output to a handler that discards it

    Several failure paths of the segment library report themselves with
    G_warning(). The default handler looks up GISBASE while logging the
    message, which is a fatal error when GISBASE is unset, as it often is
    outside a GRASS session. The process then exits with status 1 and no output
    (observed with both musl and glibc), so such a path would end the process
    the tests run in instead of just losing a message. Registering a handler
    of our own avoids that lookup entirely, following the same
    G_set_error_routine() pattern used in gui/wxpython/vdigit/wxdisplay.py
    and gui/wxpython/nviz/wxnviz.py.

    The handler is also called for G_verbose_message() output, but only when
    GRASS_VERBOSE is 3 or more, and it cannot tell the two apart: all it is
    given is the message and whether it is fatal. With GRASS_VERBOSE=-1 even
    warnings never reach it. The tests therefore do not look at the messages.
    """

    @ERROR_ROUTINE
    def handler(message, is_fatal):
        return 0

    libgis.G_set_error_routine(handler)
    try:
        yield
    finally:
        libgis.G_unset_error_routine()


@pytest.fixture
def open_segment():
    """Return a function that calls Segment_open() and closes the result

    The function takes the arguments of Segment_open(), with the file name as
    a path or None for NULL. It checks the return code against `expect`
    (1, success, unless a test says otherwise) and returns the SEGMENT.

    Every SEGMENT handed out is passed to Segment_close() when the test ends,
    even if an assertion failed. That is harmless for one a test has closed
    itself or that never opened: Segment_close() returns -1 for those and
    does nothing.

    Segment_open() opens its file without O_BINARY, so on Windows it relies on
    the binary default file mode that libgis initialization sets, see
    lib/gis/gisinit.c. That initialization comes with importing grass.lib.gis,
    as this file does: the binding translates the G_no_gisinit() macro into a
    call that runs at import time.
    """
    handed_out = []

    def open_it(fname, nrows, ncols, srows, scols, length, nseg, expect=1):
        seg = libsegment.SEGMENT()
        handed_out.append(seg)
        return_code = libsegment.Segment_open(
            byref(seg),
            None if fname is None else os.fsencode(fname),
            nrows,
            ncols,
            srows,
            scols,
            length,
            nseg,
        )
        assert return_code == expect
        return seg

    yield open_it
    for seg in handed_out:
        libsegment.Segment_close(byref(seg))


@pytest.fixture
def make_segment_fd(tmp_path):
    """Return a function that makes a file and opens it for Segment_format()

    The function takes the initial contents of the file, which are written
    before the file is opened, and returns a descriptor on it that is open
    for reading and writing at offset 0. Segment_release() does not close it,
    so every descriptor handed out is closed when the test ends.

    The descriptor is opened by the C runtime that the segment library uses.
    On Windows, the MinGW build of GRASS uses msvcrt, not the runtime Python
    uses, and the two have separate descriptor tables. That is why msvcrt is
    loaded here in the same way as in lib/gis/testsuite/test_gis_lib_getl.py,
    see commit 7f80082aa3 (#5546).
    """
    if sys.platform == "win32":
        msvcrt = ctypes.cdll.LoadLibrary(ctypes.util.find_library("msvcrt"))

        def open_fd(path):
            return msvcrt._open(os.fsencode(path), os.O_RDWR | os.O_BINARY)

        close_fd = msvcrt._close
    else:

        def open_fd(path):
            return os.open(path, os.O_RDWR)

        close_fd = os.close

    handed_out = []

    def make(contents=b""):
        path = tmp_path / f"segment_file_{len(handed_out)}"
        path.write_bytes(contents)
        fd = open_fd(path)
        assert fd >= 0
        handed_out.append(fd)
        return fd

    yield make
    for fd in handed_out:
        close_fd(fd)
