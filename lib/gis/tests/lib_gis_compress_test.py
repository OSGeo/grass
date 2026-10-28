"""Tests of the compression methods in the library

Each method must expand what it compressed and report errors. ZLIB and BZIP2
must write standard streams, whatever implementation the library uses, which
the tests check with Python's zlib and bz2 modules. Compressing and expanding
from several threads at once must give the same bytes as in one thread, also
with threads which exit after one use.
"""

import bz2
import ctypes
import math
import random
import struct
import subprocess
import sys
import threading
import zlib
from concurrent.futures import ThreadPoolExecutor

import pytest

from grass.lib.gis import (
    G_check_compressor,
    G_compress,
    G_compress_bound,
    G_compressor_number,
    G_expand,
)


def number(name):
    """Compressor number, or a skip mark when it is not compiled in"""
    value = G_compressor_number(name.encode())
    if value < 1 or G_check_compressor(value) != 1:
        return pytest.param(name, marks=pytest.mark.skip(f"no {name} support"))
    return name


COMPRESSORS = [number(name) for name in ["ZLIB", "LZ4", "BZIP2", "ZSTD"]]
STANDARD = {"ZLIB": zlib, "BZIP2": bz2}

# One row of 10000 FCELL values, compressible but not trivially
DATA = b"".join(
    struct.pack(">f", round(100 * math.sin(i / 50), 1)) for i in range(10000)
)
RANDOM_DATA = random.Random(42).randbytes(len(DATA))

# Single calls are made in a separate process in the session because
# G_gisinit() reads GRASS_ZLIB_LEVEL only once per process and warnings
# (on errors) need the session environment. The process gets the default
# level 1 unless a test sets another one, whatever the level of pytest is.
SCRIPT = """
import ctypes
import sys

from grass.lib.gis import G_compress, G_compress_bound, G_expand, G_gisinit

G_gisinit("lib_gis_compress_test")
operation, number = sys.argv[1], int(sys.argv[2])
data = sys.stdin.buffer.read()
src = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
if operation == "compress":
    function = G_compress
    dst_sz = G_compress_bound(len(data), number)
else:
    function = G_expand
    dst_sz = int(sys.argv[3])
dst = (ctypes.c_ubyte * dst_sz)()
result = function(src, len(data), dst, dst_sz, number)
sys.stdout.buffer.write(b"%d\\n" % result + bytes(dst[: max(result, 0)]))
"""


def run_script(session, args, data, level=1):
    """Run the script and return its result (size or error code) and data"""
    env = session.env.copy()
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


def compress(session, name, data, level=1):
    """Compress data with G_compress() in a separate process"""
    args = ["compress", str(G_compressor_number(name.encode()))]
    return run_script(session, args, data, level=level)


def expand(session, name, stream, size):
    """Expand stream with G_expand() into a buffer of a given size"""
    args = ["expand", str(G_compressor_number(name.encode())), str(size)]
    return run_script(session, args, stream)


@pytest.mark.parametrize("name", COMPRESSORS)
def test_round_trip(xy_session_for_module, name):
    """Data compressed by the library is expanded by the library"""
    size, stream = compress(xy_session_for_module, name, DATA)
    assert 0 < size < len(DATA)
    assert len(stream) == size
    size, data = expand(xy_session_for_module, name, stream, len(DATA))
    assert size == len(DATA)
    assert data == DATA


@pytest.mark.parametrize("name", COMPRESSORS)
def test_compress_not_smaller(xy_session_for_module, name):
    """Output not smaller than input is reported as not compressible (-2)"""
    size, unused = compress(xy_session_for_module, name, RANDOM_DATA)
    # BZIP2 reports the full output buffer as an error (-1). Both make the
    # caller write the row uncompressed.
    assert size == -2 or (name == "BZIP2" and size == -1)


@pytest.mark.parametrize("difference", [-1, 1])
@pytest.mark.parametrize("name", COMPRESSORS)
def test_expand_size_mismatch(xy_session_for_module, name, difference):
    """Expanded size different from the expected one is an error (-1)"""
    unused, stream = compress(xy_session_for_module, name, DATA)
    size, unused = expand(xy_session_for_module, name, stream, len(DATA) + difference)
    assert size == -1


# LZ4 and ZSTD streams are written without checksums, so they are not here.
@pytest.mark.parametrize("name", ["ZLIB", "BZIP2"])
def test_expand_corrupt_stream(xy_session_for_module, name):
    """Corrupt data is an error (-1)"""
    stream = bytearray(STANDARD[name].compress(DATA))
    stream[len(stream) // 2] ^= 0xFF
    size, unused = expand(xy_session_for_module, name, bytes(stream), len(DATA))
    assert size == -1


@pytest.mark.parametrize("name", ["ZLIB", "BZIP2"])
def test_compress_writes_standard_stream(xy_session_for_module, name):
    """Compressed data is a stream which Python can expand"""
    unused, stream = compress(xy_session_for_module, name, DATA)
    assert STANDARD[name].decompress(stream) == DATA


@pytest.mark.parametrize(("name", "level"), [("ZLIB", 0), ("ZLIB", 6), ("BZIP2", 9)])
def test_expand_reads_standard_stream(xy_session_for_module, name, level):
    """Data compressed by Python is expanded"""
    stream = STANDARD[name].compress(DATA, level)
    size, data = expand(xy_session_for_module, name, stream, len(DATA))
    assert size == len(DATA)
    assert data == DATA


def test_zlib_level(xy_session_for_module):
    """ZLIB compresses better at a higher GRASS_ZLIB_LEVEL"""
    size_1, unused = compress(xy_session_for_module, "ZLIB", DATA, level=1)
    size_9, stream_9 = compress(xy_session_for_module, "ZLIB", DATA, level=9)
    assert 0 < size_9 < size_1 < len(DATA)
    assert zlib.decompress(stream_9) == DATA


def test_zlib_level_0_not_smaller(xy_session_for_module):
    """ZLIB level 0 does not compress, which is reported as -2"""
    size, unused = compress(xy_session_for_module, "ZLIB", DATA, level=0)
    assert size == -2


def make_rows(count, size):
    """Return rows of bytes which compress, but each one differently"""
    rows = []
    for seed in range(count):
        generator = random.Random(seed)
        values = [generator.randrange(seed % 7 + 2) for unused in range(size // 4)]
        rows.append(bytes(value for value in values for unused in range(4)))
    return rows


def compress_in_process(name, data):
    """Compress data in this process, return the result and the stream"""
    number = G_compressor_number(name.encode())
    src = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    dst = (ctypes.c_ubyte * G_compress_bound(len(data), number))()
    size = G_compress(src, len(data), dst, len(dst), number)
    return size, bytes(dst[: max(size, 0)])


def round_trip_in_process(name, data):
    """Compress and expand data in this process, return both results"""
    number = G_compressor_number(name.encode())
    size, compressed = compress_in_process(name, data)
    assert 0 < size < len(data)
    src = (ctypes.c_ubyte * size).from_buffer_copy(compressed)
    dst = (ctypes.c_ubyte * len(data))()
    assert G_expand(src, size, dst, len(data), number) == len(data)
    return compressed, bytes(dst)


def skip_without_compression(name):
    """Skip ZLIB when GRASS_ZLIB_LEVEL of this process turns compression off

    The thread tests run in this process, where importing grass.lib.gis
    already read GRASS_ZLIB_LEVEL, so the level cannot be set by the test.
    """
    if compress_in_process(name, DATA)[0] == -2:
        pytest.skip(f"{name} does not compress with the settings of this process")


@pytest.mark.parametrize("name", COMPRESSORS)
def test_thread_pool(name):
    """Threads of a pool give the same bytes as one thread"""
    skip_without_compression(name)
    rows = make_rows(count=32, size=20000)
    expected = [round_trip_in_process(name, row)[0] for row in rows]
    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(
            executor.map(lambda row: round_trip_in_process(name, row), rows * 4)
        )
    for i, (compressed, expanded) in enumerate(results):
        assert compressed == expected[i % len(rows)]
        assert expanded == rows[i % len(rows)]


@pytest.mark.parametrize("name", COMPRESSORS)
def test_short_lived_threads(name):
    """Threads which exit after one row give the same bytes as one thread"""
    skip_without_compression(name)
    rows = make_rows(count=16, size=20000)
    expected = [round_trip_in_process(name, row)[0] for row in rows]
    results = [None] * len(rows)

    def run(i):
        # An exception in a thread would be lost, so it is kept as the result.
        try:
            results[i] = round_trip_in_process(name, rows[i])
        except BaseException as error:
            results[i] = error

    threads = [threading.Thread(target=run, args=(i,)) for i in range(len(rows))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    for i, result in enumerate(results):
        assert not isinstance(result, BaseException), result
        compressed, expanded = result
        assert compressed == expected[i]
        assert expanded == rows[i]
