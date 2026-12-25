# SPDX-FileCopyrightText: 2026 Vaclav Petras
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of writing and reading raster rows

Maps of each type are written without compression, with RLE, and with ZSTD,
with compressed and uncompressed null files, and with widths around the
8 cells of a byte of null bits and wide enough for rows to be stored
compressed. ZSTD stands for the other compressors, which the library calls
the same way. The maps are read back into buffers of each type, in the
map's region and in regions which resample the map. The expected values
are computed with NumPy from the expressions which created the maps, so
they do not come from the library.
"""

import io
import json
from itertools import pairwise

import numpy as np
import pytest

from grass.experimental import TemporaryMapsetSession
from grass.lib.gis import G_check_compressor, G_compressor_number
from grass.tools import Tools

ROWS = 5
# 1 is less than one byte of null bits, 9 is one byte and a part, and 300
# is 37.5 bytes and longer than the longest run RLE stores in one piece (255
# cells). At 300 columns, the null rows and the CELL rows with runs are stored
# compressed.
WIDTHS = [1, 9, 300]

# Row 1 has small values (1 byte per CELL), row 2 only nulls, row 3 negative
# values (4 bytes per CELL) and large values with some nulls, row 4 a single
# run of one value with 2 bytes per CELL in the CELL map (split by RLE at 300
# columns) and runs of 3 in the FP maps, and row 5 values with 3 bytes per CELL
# in runs of 3 (several runs for RLE).
# The DCELL values of row 3 need double precision. All FP values are within
# the range of CELL, because the maps are also read as CELL.
EXPRESSIONS = {
    "cell": "if(row() == 1, col() % 5, if(row() == 2, null(), "
    "if(row() == 3, if(col() % 4 == 0, null(), col() * 1000003 - 5000000), "
    "if(row() == 4, 300, col() / 3 * 70000))))",
    "fcell": "if(row() == 1, float(1.5), if(row() == 2, null(), "
    "if(row() == 3, if(col() % 4 == 0, null(), float(col() * 0.37 - 2)), "
    "if(row() == 4, float(col() / 3), float(col() / 3 * 70000)))))",
    "dcell": "if(row() == 1, double(col()), if(row() == 2, null(), "
    "if(row() == 3, if(col() % 4 == 0, null(), col() * 0.001 + 1000000.0), "
    "if(row() == 4, double(col() / 3), double(col() / 3 * 70000)))))",
}


def available(name):
    """Compressor name, or a skip mark when it is not compiled in"""
    if G_check_compressor(G_compressor_number(name.encode())) != 1:
        return pytest.param(name, marks=pytest.mark.skip(f"no {name} support"))
    return name


def expected_values(name, cols):
    """Values of the map of EXPRESSIONS with cols columns, nulls as NaN"""
    col = np.arange(1, cols + 1)
    if name == "cell":
        first, third, fourth = col % 5, col * 1000003 - 5000000, np.full(cols, 300)
    elif name == "fcell":
        first, third = np.full(cols, 1.5), (col * 0.37 - 2).astype(np.float32)
        fourth = col // 3
    else:
        first, third, fourth = col, col * 0.001 + 1e6, col // 3
    nulls = np.full(cols, np.nan)
    rows = [first, nulls, third, fourth, col // 3 * 70000]
    values = np.array(rows, dtype=np.float64)
    values[2, col % 4 == 0] = np.nan
    return values


READ_SCRIPT = """\
import ctypes
import io
import json
import sys

import numpy as np

from grass.lib.gis import Cell_head, G_adjust_Cell_head, G_get_window, G_gisinit
from grass.lib.raster import Rast_close, Rast_get_row, Rast_open_old, Rast_set_window

G_gisinit("lib_raster_row_codec_test")
for region, names in json.loads(sys.argv[1]):
    window = Cell_head()
    G_get_window(ctypes.byref(window))
    for key, value in region.items():
        setattr(window, key, value)
    G_adjust_Cell_head(ctypes.byref(window), 1, 1)
    Rast_set_window(ctypes.byref(window))
    for name in names:
        fd = Rast_open_old(name, "")
        for buf_type, dtype in enumerate([np.int32, np.float32, np.float64]):
            values = np.empty((window.rows, window.cols), dtype=dtype)
            for row, buf in enumerate(values):
                Rast_get_row(fd, buf.ctypes.data_as(ctypes.c_void_p), row, buf_type)
            # NumPy needs a seekable file to save to.
            output = io.BytesIO()
            np.save(output, values)
            sys.stdout.buffer.write(output.getbuffer())
        Rast_close(fd)
"""

# Map and buffer types in the order of CELL_TYPE, FCELL_TYPE and DCELL_TYPE
TYPES = ["CELL", "FCELL", "DCELL"]
DTYPES = [np.int32, np.float32, np.float64]


def map_region(cols):
    """Region of the maps with cols columns, as given to read()"""
    return {
        "north": ROWS,
        "south": 0,
        "west": 0,
        "east": cols,
        "rows": ROWS,
        "cols": cols,
    }


def read(run_library_script, env, regions):
    """Read maps with Rast_get_row() into CELL, FCELL and DCELL buffers

    The regions are pairs of a region (north, south, west, east, rows, cols)
    and the names of the maps to read in it. Returns for each pair a
    dictionary of the map name and a list of its values in each buffer type.
    """
    output = io.BytesIO(run_library_script(env, READ_SCRIPT, json.dumps(regions)))
    return [
        {name: [np.load(output) for _ in DTYPES] for name in names}
        for _, names in regions
    ]


def as_read(values, buf_type, map_type):
    """Values (NaN for nulls) as Rast_get_row() gives them in buf_type"""
    if TYPES[buf_type] == "CELL":
        if TYPES[map_type] != "CELL":
            # The quantization rules which the library writes for new FP
            # maps round half away from zero.
            values = np.trunc(values + np.copysign(0.5, values))
        return np.where(np.isnan(values), np.iinfo(np.int32).min, values).astype(
            np.int32
        )
    return values.astype(DTYPES[buf_type])


def check_read(values, expected, map_type, message):
    """Check values read into each buffer type against expected values"""
    for buf_type, actual in enumerate(values):
        np.testing.assert_array_equal(
            actual,
            as_read(expected, buf_type, map_type),
            err_msg=f"{message}, read as {TYPES[buf_type]}",
        )


def resample(values, region):
    """Nearest neighbor resampling of a map's values to region, as the library does

    The map's cells are 1 by 1 with the south-west corner at 0, 0. A cell of
    the region gets the value of the map cell containing its center, cells
    outside of the map are null.
    """
    rows, cols = values.shape
    ns_res = (region["north"] - region["south"]) / region["rows"]
    ew_res = (region["east"] - region["west"]) / region["cols"]
    y = region["north"] - (np.arange(region["rows"]) + 0.5) * ns_res
    x = region["west"] + (np.arange(region["cols"]) + 0.5) * ew_res
    map_rows = np.floor(rows - y).astype(int)
    map_cols = np.floor(x).astype(int)
    out = np.full((region["rows"], region["cols"]), np.nan)
    inside = (map_cols >= 0) & (map_cols < cols)
    for i, r in enumerate(map_rows):
        if 0 <= r < rows:
            out[i, inside] = values[r, map_cols[inside]]
    return out


def stored_rows(path, rows):
    """Rows of a compressed data or null file as stored, split by the row index"""
    data = path.read_bytes()
    size = data[0]
    offsets = [
        int.from_bytes(data[1 + i * size : 1 + (i + 1) * size], "big")
        for i in range(rows + 1)
    ]
    return [data[start:end] for start, end in pairwise(offsets)]


def check_rows_compressed(paths, cols, compress_nulls):
    """Check that the rows which should be compressed at cols are compressed

    Rows which compression would not make smaller are stored raw, so this
    checks that the round trip reaches the decompression code.
    """
    rows = stored_rows(paths[f"cell_{cols}", "cell", ""], ROWS)
    # A CELL row starts with its number of bytes per value, the least which
    # holds all values of the row.
    assert [row[0] for row in rows] == [1, 1, 4, 2, 3]
    # Rows 2, 4 and 5 have runs, so they are stored compressed.
    for row in rows[1], rows[3], rows[4]:
        assert len(row) < 1 + row[0] * cols
    if compress_nulls == "1":
        for name in EXPRESSIONS:
            path = paths[f"{name}_{cols}", "cell_misc", "nullcmpr"]
            for row in stored_rows(path, ROWS):
                assert len(row) < (cols + 7) // 8


def check_uncompressed_files(paths, name, cols, compress_nulls):
    """Check the files of an uncompressed map against a NumPy encoding

    Reading back the values does not check that null cells have zeros in the
    data file or that the uncompressed null file has the expected bits.
    """
    values = expected_values(name, cols)
    nulls = np.isnan(values)
    values[nulls] = 0
    if name == "cell":
        # Big-endian sign and magnitude, 4 bytes because row 3 has negative values.
        magnitude = np.abs(values).astype(np.uint32)
        data = np.where(values < 0, magnitude | 0x80000000, magnitude)
        data = data.astype(">u4")
    else:
        data = values.astype(">f4" if name == "fcell" else ">f8")
    element = "cell" if name == "cell" else "fcell"
    assert paths[f"{name}_{cols}", element, ""].read_bytes() == data.tobytes()
    if compress_nulls == "0":
        path = paths[f"{name}_{cols}", "cell_misc", "null"]
        assert path.read_bytes() == np.packbits(nulls, axis=1).tobytes()


@pytest.mark.parametrize("compress_nulls", ["0", "1"])
@pytest.mark.parametrize("compressor", ["NONE", "RLE", available("ZSTD")])
def test_write_read_round_trip(
    session, run_library_script, map_files, compressor, compress_nulls
):
    """Values written with each compressor are read back unchanged"""
    env = session.env.copy()
    env["GRASS_COMPRESS_NULLS"] = compress_nulls
    if compressor != "NONE":
        env["GRASS_COMPRESSOR"] = compressor
    tools = Tools(session=session, env=env)
    # The data and null files of all maps, looked up in one process
    files = [
        (f"{name}_{cols}", element, file)
        for cols in WIDTHS
        for name in EXPRESSIONS
        for element, file in [
            ("cell" if name == "cell" else "fcell", ""),
            ("cell_misc", "null"),
            ("cell_misc", "nullcmpr"),
        ]
    ]
    paths = dict(zip(files, map_files(env, files), strict=True))
    regions = []
    for cols in WIDTHS:
        tools.g_region(n=ROWS, s=0, w=0, e=cols, res=1)
        names = [f"{name}_{cols}" for name in EXPRESSIONS]
        regions.append((map_region(cols), names))
        tools.r_mapcalc(
            expression="\n".join(
                f"{name} = {expression}"
                for name, expression in zip(names, EXPRESSIONS.values(), strict=True)
            )
        )
        if compressor == "NONE":
            # GRASS_COMPRESSOR=NONE falls back to the default, so uncompress here.
            tools.r_compress(map=names, flags="u")
        # Output is map|type|compressor|compressed nulls. FP maps do not use RLE.
        info = tools.r_compress(map=names, flags="g").text.splitlines()
        for name, line in zip(EXPRESSIONS, info, strict=True):
            used = "ZLIB" if compressor == "RLE" and name != "cell" else compressor
            assert line.split("|")[2:] == [
                used,
                "YES" if compress_nulls == "1" else "NO",
            ]
        if compressor == "NONE":
            for name in EXPRESSIONS:
                check_uncompressed_files(paths, name, cols, compress_nulls)
        elif cols == WIDTHS[-1]:
            check_rows_compressed(paths, cols, compress_nulls)
    for cols, maps in zip(WIDTHS, read(run_library_script, env, regions), strict=True):
        for map_type, name in enumerate(EXPRESSIONS):
            check_read(
                maps[f"{name}_{cols}"],
                expected_values(name, cols),
                map_type,
                f"{name}_{cols}",
            )


def test_read_resampled(session, run_library_script):
    """Reading in regions other than the map's region resamples correctly"""
    cols = 23
    tools = Tools(session=session)
    tools.g_region(n=ROWS, s=0, w=0, e=cols, res=1)
    tools.r_mapcalc(
        expression="\n".join(f"{name} = {e}" for name, e in EXPRESSIONS.items())
    )
    full = map_region(cols)
    regions = [
        {**full, "rows": ROWS * 3, "cols": cols * 3},
        {**full, "rows": 1, "cols": 5},
        # Not aligned with the map's cells and partly outside of the map.
        {
            "north": ROWS + 1.3,
            "south": -0.7,
            "west": -2.4,
            "east": cols + 1.6,
            "rows": 4,
            "cols": 26,
        },
        # The map's number of columns, but shifted by one cell.
        {**full, "west": -1, "east": cols - 1},
        # The map's columns, with rows outside of the map and finer rows.
        {**full, "north": ROWS + 1, "south": -1, "rows": (ROWS + 2) * 2},
    ]
    results = read(
        run_library_script,
        session.env,
        [(region, list(EXPRESSIONS)) for region in regions],
    )
    for region, maps in zip(regions, results, strict=True):
        for map_type, name in enumerate(EXPRESSIONS):
            expected = resample(expected_values(name, cols), region)
            check_read(maps[name], expected, map_type, f"{name} in {region}")


WRITE_SCRIPT = """\
import ctypes
import json
import sys

import numpy as np

from grass.lib.gis import G_gisinit
from grass.lib.raster import Rast_close, Rast_open_new, Rast_put_row

G_gisinit("lib_raster_row_codec_test")
values = np.array(json.loads(sys.argv[1]))
nulls = np.isnan(values)
for buf_type, map_type in json.loads(sys.argv[2]):
    dtype = [np.int32, np.float32, np.float64][buf_type]
    rows = np.where(nulls, 0, values).astype(dtype)
    rows[nulls] = np.iinfo(np.int32).min if buf_type == 0 else np.nan
    fd = Rast_open_new(f"converted_{buf_type}_{map_type}", map_type)
    for row in rows:
        Rast_put_row(fd, row.ctypes.data_as(ctypes.c_void_p), buf_type)
    Rast_close(fd)
"""

# Pairs of buffer type and map type. Rows given in the map type are tested
# by test_write_read_round_trip.
CONVERSIONS = [(a, b) for a in range(3) for b in range(3) if a != b]
# Fractions which a cast truncates and rounding does not (-7.75 and 255.9),
# halves, which reading FP maps as CELL rounds away from zero (0.5 and
# -2.5), and nulls.
CONVERSION_VALUES = [
    [-7.75, 0.5, 3.25, -2.5, np.nan],
    [1.0, -2.0, 0.0, 255.9, np.nan],
]


@pytest.fixture(scope="module")
def converted_maps(session_for_module, run_library_script):
    """Values read from the maps written from rows of CONVERSIONS"""
    with TemporaryMapsetSession(env=session_for_module.env) as session:
        rows, cols = np.shape(CONVERSION_VALUES)
        Tools(session=session).g_region(n=rows, s=0, w=0, e=cols, res=1)
        run_library_script(
            session.env,
            WRITE_SCRIPT,
            json.dumps(CONVERSION_VALUES),
            json.dumps(CONVERSIONS),
        )
        region = {
            "north": rows,
            "south": 0,
            "west": 0,
            "east": cols,
            "rows": rows,
            "cols": cols,
        }
        names = [f"converted_{a}_{b}" for a, b in CONVERSIONS]
        (maps,) = read(run_library_script, session.env, [(region, names)])
        return maps


@pytest.mark.parametrize(
    ("buf_type", "map_type"),
    CONVERSIONS,
    ids=[f"{TYPES[a]}-{TYPES[b]}" for a, b in CONVERSIONS],
)
def test_write_type_conversion(converted_maps, buf_type, map_type):
    """Rows given in another type are converted by a C cast, nulls kept

    This is the current implementation. Rast_put_row() does not document
    the conversion.
    """
    values = np.array(CONVERSION_VALUES)
    nulls = np.isnan(values)
    expected = np.where(nulls, 0, values).astype(DTYPES[buf_type])
    expected = expected.astype(DTYPES[map_type]).astype(np.float64)
    expected[nulls] = np.nan
    name = f"converted_{buf_type}_{map_type}"
    check_read(converted_maps[name], expected, map_type, name)
