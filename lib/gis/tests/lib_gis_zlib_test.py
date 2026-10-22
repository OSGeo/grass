"""Tests of ZLIB compression in the library

The compressed rows must be standard zlib streams (RFC 1950), whatever
implementation the library uses. The tests check this against Python's zlib
module.
"""

import math
import random
import struct
import subprocess
import sys
import zlib

import numpy as np
import pytest

from grass.script import array as garray
from grass.tools import Tools

ZLIB = 2  # compressor number of ZLIB in G_compress_bound()

# One row of 10000 FCELL values, compressible but not trivially
DATA = b"".join(
    struct.pack(">f", round(100 * math.sin(i / 50), 1)) for i in range(10000)
)
RANDOM_DATA = random.Random(42).randbytes(len(DATA))

# The library functions are called in a separate process in the session
# because G_gisinit() reads GRASS_ZLIB_LEVEL only once per process and
# warnings (on errors) need the session environment.
SCRIPT = """
import ctypes
import sys

from grass.lib.gis import G_compress_bound, G_gisinit, G_zlib_compress, G_zlib_expand

G_gisinit("lib_gis_zlib_test")
operation = sys.argv[1]
data = sys.stdin.buffer.read()
src = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
if operation == "compress":
    function = G_zlib_compress
    dst_sz = G_compress_bound(len(data), {zlib})
else:
    function = G_zlib_expand
    dst_sz = int(sys.argv[2])
dst = (ctypes.c_ubyte * dst_sz)()
result = function(src, len(data), dst, dst_sz)
sys.stdout.buffer.write(b"%d\\n" % result + bytes(dst[: max(result, 0)]))
""".format(zlib=ZLIB)


def run_script(session, args, data, level=None):
    """Run the script and return its result (size or error code) and data"""
    env = session.env.copy()
    if level is not None:
        env["GRASS_ZLIB_LEVEL"] = str(level)
    output = subprocess.run(
        [sys.executable, "-c", SCRIPT, *args],
        input=data,
        capture_output=True,
        env=env,
        check=True,
    ).stdout
    result, data = output.split(b"\n", 1)
    return int(result), data


def zlib_compress(session, data, level):
    """Compress data with G_zlib_compress() at a given level"""
    return run_script(session, ["compress"], data, level=level)


def zlib_expand(session, stream, size):
    """Expand stream with G_zlib_expand() into a buffer of a given size"""
    return run_script(session, ["expand", str(size)], stream)


@pytest.mark.parametrize("level", [1, 6, 9])
def test_compress_writes_zlib_stream(xy_session_for_module, level):
    """Compressed data is a zlib stream smaller than the input"""
    size, stream = zlib_compress(xy_session_for_module, DATA, level)
    assert 0 < size < len(DATA)
    assert len(stream) == size
    assert zlib.decompress(stream) == DATA


@pytest.mark.parametrize(
    ("data", "level"), [(RANDOM_DATA, 1), (DATA, 0)], ids=["random", "level_0"]
)
def test_compress_not_smaller(xy_session_for_module, data, level):
    """Output not smaller than input is reported as not compressible (-2)"""
    size, unused = zlib_compress(xy_session_for_module, data, level)
    assert size == -2


@pytest.mark.parametrize("level", [0, 1, 6, 9])
def test_expand_reads_zlib_stream(xy_session_for_module, level):
    """Data compressed by zlib is expanded"""
    stream = zlib.compress(DATA, level)
    size, data = zlib_expand(xy_session_for_module, stream, len(DATA))
    assert size == len(DATA)
    assert data == DATA


def test_expand_round_trip(xy_session_for_module):
    """Data compressed by the library is expanded by the library"""
    unused, stream = zlib_compress(xy_session_for_module, DATA, 1)
    size, data = zlib_expand(xy_session_for_module, stream, len(DATA))
    assert size == len(DATA)
    assert data == DATA


@pytest.mark.parametrize("difference", [-1, 1])
def test_expand_size_mismatch(xy_session_for_module, difference):
    """Expanded size different from the expected one is an error (-1)"""
    stream = zlib.compress(DATA)
    size, unused = zlib_expand(xy_session_for_module, stream, len(DATA) + difference)
    assert size == -1


def test_expand_corrupt_stream(xy_session_for_module):
    """Corrupt data is an error (-1)"""
    stream = bytearray(zlib.compress(DATA))
    stream[len(stream) // 2] ^= 0xFF
    size, unused = zlib_expand(xy_session_for_module, bytes(stream), len(DATA))
    assert size == -1


@pytest.mark.parametrize("map_type", ["int", "float", "double"])
def test_raster_round_trip(xy_session_for_module, tools, map_type):
    """Raster map written with ZLIB compression reads back unchanged"""
    zlib_env = xy_session_for_module.env.copy()
    zlib_env["GRASS_COMPRESSOR"] = "ZLIB"
    zlib_tools = Tools(env=zlib_env)
    source = f"source_{map_type}"
    copy = f"zlib_{map_type}"
    tools.g_region(rows=60, cols=50)
    tools.r_mapcalc(
        expression=(
            f"{source} = "
            f"{map_type}(if(row() == col(), null(), 100 * sin(row() * col())))"
        )
    )
    zlib_tools.r_mapcalc(expression=f"{copy} = {source}")
    assert tools.r_compress(map=copy, flags="g").text.split("|")[2] == "ZLIB"
    np.testing.assert_array_equal(
        garray.array(copy, env=xy_session_for_module.env),
        garray.array(source, env=xy_session_for_module.env),
    )
