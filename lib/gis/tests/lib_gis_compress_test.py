# SPDX-FileCopyrightText: 2026 Vaclav Petras
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of the compression methods in the library

Each method must expand what it compressed and report errors. ZLIB and BZIP2
must write standard streams, whatever implementation the library uses, which
the tests check with Python's zlib and bz2 modules. Compressing and expanding
from several threads, including threads which exit after one use, must give the
same bytes as in one thread. ZSTD must give the same bytes as a new ZSTD
context. Threads which exit must not leave memory allocated.
"""

import bz2
import ctypes
import functools
import math
import random
import struct
import subprocess
import sys
import threading
import zlib
from concurrent.futures import ThreadPoolExecutor

import pytest

import grass.lib.gis
from grass.lib.gis import (
    G_check_compressor,
    G_compress,
    G_compress_bound,
    G_compressor_number,
    G_expand,
)


def compressor_param(name, *values):
    """Compressor name and values as a test parameter, skipped when not compiled in"""
    value = G_compressor_number(name.encode())
    if value < 1 or G_check_compressor(value) != 1:
        return pytest.param(name, *values, marks=pytest.mark.skip(f"no {name} support"))
    return pytest.param(name, *values)


COMPRESSORS = [compressor_param(name) for name in ["ZLIB", "LZ4", "BZIP2", "ZSTD"]]
STANDARD = {"ZLIB": zlib, "BZIP2": bz2}
STANDARD_COMPRESSORS = [compressor_param(name) for name in STANDARD]

# One row of 10000 FCELL values, compressible but not trivially
DATA = b"".join(
    struct.pack(">f", round(100 * math.sin(i / 50), 1)) for i in range(10000)
)
RANDOM_DATA = random.Random(42).randbytes(len(DATA))

# Single calls run in a separate process in the session because G_gisinit()
# reads GRASS_ZLIB_LEVEL only once per process and warnings on errors need the
# session. The process always gets a level, 1 unless a test sets another one.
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


@pytest.fixture(scope="module")
def compressed(xy_session_for_module):
    """Function returning DATA compressed by a compressor, made once per module"""
    streams = {}

    def get(name):
        if name not in streams:
            size, streams[name] = compress(xy_session_for_module, name, DATA)
            assert 0 < size < len(DATA)
        return streams[name]

    return get


@pytest.mark.parametrize("name", COMPRESSORS)
def test_compress_not_smaller(xy_session_for_module, name):
    """Output not smaller than input is reported as not compressible (-2)"""
    size, _ = compress(xy_session_for_module, name, RANDOM_DATA)
    assert size == -2


@pytest.mark.parametrize("difference", [-1, 1])
@pytest.mark.parametrize("name", COMPRESSORS)
def test_expand_size_mismatch(xy_session_for_module, compressed, name, difference):
    """Expanded size different from the expected one is an error (-1)"""
    stream = compressed(name)
    size, _ = expand(xy_session_for_module, name, stream, len(DATA) + difference)
    assert size == -1


@pytest.mark.parametrize("name", STANDARD_COMPRESSORS)
def test_expand_corrupt_stream(xy_session_for_module, name):
    """Corrupt data is an error (-1)

    LZ4 and ZSTD streams are written without checksums, so they are not tested.
    """
    stream = bytearray(STANDARD[name].compress(DATA))
    stream[len(stream) // 2] ^= 0xFF
    size, _ = expand(xy_session_for_module, name, bytes(stream), len(DATA))
    assert size == -1


@pytest.mark.parametrize("name", STANDARD_COMPRESSORS)
def test_compress_writes_standard_stream(compressed, name):
    """Compressed data is a stream which Python can expand"""
    assert STANDARD[name].decompress(compressed(name)) == DATA


@pytest.mark.parametrize(
    ("name", "level"),
    [
        compressor_param("ZLIB", 0),
        compressor_param("ZLIB", 6),
        compressor_param("BZIP2", 9),
    ],
)
def test_expand_reads_standard_stream(xy_session_for_module, name, level):
    """Data compressed by Python is expanded"""
    stream = STANDARD[name].compress(DATA, level)
    size, data = expand(xy_session_for_module, name, stream, len(DATA))
    assert size == len(DATA)
    assert data == DATA


def test_zlib_level(xy_session_for_module):
    """ZLIB compresses better at a higher GRASS_ZLIB_LEVEL"""
    size_1, _ = compress(xy_session_for_module, "ZLIB", DATA, level=1)
    size_9, stream_9 = compress(xy_session_for_module, "ZLIB", DATA, level=9)
    assert 0 < size_9 < size_1 < len(DATA)
    assert zlib.decompress(stream_9) == DATA


def test_zlib_level_0_not_smaller(xy_session_for_module):
    """ZLIB level 0 does not compress, which is reported as -2"""
    size, _ = compress(xy_session_for_module, "ZLIB", DATA, level=0)
    assert size == -2


def make_rows(count):
    """Return rows of bytes which compress, each with different values

    Row sizes cycle through 100, 20000, and 300000 bytes, so that compressors
    which keep state between calls get rows of a different size each time.
    For ZSTD, the sizes fall into different groups of compression parameters.
    """
    rows = []
    for seed in range(count):
        generator = random.Random(seed)
        size = (100, 20_000, 300_000)[seed % 3]
        alphabet = bytes(value % (seed % 7 + 2) for value in range(256))
        values = generator.randbytes(size // 4).translate(alphabet)
        row = bytearray(size)
        for offset in range(4):
            row[offset::4] = values
        rows.append(bytes(row))
    return rows


@functools.cache
def zstd_library():
    """Return the libzstd which the GRASS library is linked with

    The library already loaded in the process is used, so that another copy
    of libzstd with a different output is not used. On Windows, it is the
    libzstd DLL which is loaded, under one of its usual names. Elsewhere,
    symbols are looked up through the GRASS library, which also searches the
    libraries it depends on.
    """
    if sys.platform == "win32":
        get_module_handle = ctypes.windll.kernel32.GetModuleHandleW
        get_module_handle.restype = ctypes.c_void_p
        for name in ["zstd.dll", "libzstd.dll"]:
            handle = get_module_handle(name)
            if handle:
                library = ctypes.CDLL(name, handle=handle)
                break
        else:
            pytest.skip("the libzstd DLL of the GRASS library was not found")
    else:
        # _libs is private to the ctypesgen output, but it is where the
        # bindings keep the GRASS library they loaded.
        library = ctypes.CDLL(next(iter(grass.lib.gis._libs.values()))._name)
    library.ZSTD_compressBound.restype = ctypes.c_size_t
    library.ZSTD_compressBound.argtypes = [ctypes.c_size_t]
    library.ZSTD_compress.restype = ctypes.c_size_t
    library.ZSTD_compress.argtypes = [
        ctypes.c_void_p,
        ctypes.c_size_t,
        ctypes.c_void_p,
        ctypes.c_size_t,
        ctypes.c_int,
    ]
    return library


def zstd_compress_fresh(data):
    """Compress data by libzstd with a new context, as ZSTD in the library does"""
    library = zstd_library()
    dst = ctypes.create_string_buffer(library.ZSTD_compressBound(len(data)))
    # 3 is the ZSTD level of the library.
    size = library.ZSTD_compress(dst, len(dst), data, len(data), 3)
    return dst.raw[:size]


def expected_streams(name, rows):
    """Compressed rows as made by a new ZSTD context or by one thread"""
    if name == "ZSTD":
        return [zstd_compress_fresh(row) for row in rows]
    return [round_trip_in_process(name, row)[0] for row in rows]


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
    rows = make_rows(count=32)
    expected = expected_streams(name, rows)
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
    rows = make_rows(count=16)
    expected = expected_streams(name, rows)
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


def heap_in_use():
    """Bytes allocated by malloc in all arenas of this process (glibc only)"""

    class Mallinfo2(ctypes.Structure):
        _fields_ = [
            (name, ctypes.c_size_t)
            for name in (
                "arena",
                "ordblks",
                "smblks",
                "hblks",
                "hblkhd",
                "usmblks",
                "fsmblks",
                "uordblks",
                "fordblks",
                "keepcost",
            )
        ]

    libc = ctypes.CDLL(None)
    if not hasattr(libc, "mallinfo2"):
        pytest.skip("mallinfo2 from glibc is not available")
    libc.mallinfo2.restype = Mallinfo2
    info = libc.mallinfo2()
    return info.uordblks + info.hblkhd


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="needs glibc")
@pytest.mark.parametrize("name", COMPRESSORS)
def test_short_lived_threads_free_memory(name):
    """Memory which a thread used for compression is freed when it exits"""
    skip_without_compression(name)
    # Skip before the threads run when the heap size is not available.
    heap_in_use()
    row = make_rows(count=2)[1]  # a row of 20000 bytes
    count = 64
    errors = []

    def run():
        # An exception in a thread would be lost, so it is kept.
        try:
            round_trip_in_process(name, row)
        except BaseException as error:
            errors.append(error)

    def run_threads():
        for _ in range(count):
            thread = threading.Thread(target=run)
            thread.start()
            thread.join()

    # The first run warms up the allocator and Python.
    run_threads()
    before = heap_in_use()
    run_threads()
    after = heap_in_use()
    assert not errors, errors[0]
    # The limit is far below the size of a compressor context kept per thread.
    assert after - before < count * 10_000
