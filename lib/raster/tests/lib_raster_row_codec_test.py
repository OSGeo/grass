"""Tests of writing and reading raster rows (encode and decode of rows)

Maps of each type are written without compression, with RLE, and with ZSTD,
with compressed and uncompressed null files, and with widths around the
8-cell boundary of the null bitstream and wide enough for rows to be stored
compressed. ZSTD stands for the other compressors, which the library calls
the same way. The maps are read back in the map's region and in regions
which resample the map. The expected values are computed with NumPy from
the expressions which created the maps, so they do not come from the
library.
"""

from itertools import pairwise
from pathlib import Path

import numpy as np
import pytest

import grass.script as gs
from grass.script import array as garray
from grass.tools import Tools

ROWS = 5
# 1 is less than one byte of the null bitstream, 9 is one byte and a part,
# and 200 is 25 whole bytes. At 200 columns, null rows are compressed with
# LZ4 and CELL rows with the data compressor (shorter rows are stored raw
# because compression would not make them smaller).
WIDTHS = [1, 9, 200]

# Row 1 has small values (1 byte per CELL), row 2 only nulls, row 3 large
# values (4 bytes per CELL, some negative) with some nulls, and rows 4 and 5
# values with 2 and 3 bytes per CELL in runs of 3 (several runs for RLE).
EXPRESSIONS = {
    "cell": "if(row() == 1, col() % 5, if(row() == 2, null(), "
    "if(row() == 3, if(col() % 4 == 0, null(), col() * 1000003 - 5000000), "
    "if(row() == 4, col() / 3 * 300, col() / 3 * 70000))))",
    "fcell": "if(row() == 1, float(1.5), if(row() == 2, null(), "
    "if(row() == 3, if(col() % 4 == 0, null(), float(col() * 0.37 - 2)), "
    "if(row() == 4, float(col() / 3), float(col() / 3 * 70000)))))",
    "dcell": "if(row() == 1, double(col()), if(row() == 2, null(), "
    "if(row() == 3, if(col() % 4 == 0, null(), col() * 0.001 + 10000000000.0), "
    "if(row() == 4, double(col() / 3), double(col() / 3 * 70000)))))",
}


def expected_values(name, cols):
    """Values of the map of EXPRESSIONS with cols columns, nulls as NaN"""
    col = np.arange(1, cols + 1)
    if name == "cell":
        first, third, fourth = col % 5, col * 1000003 - 5000000, col // 3 * 300
    elif name == "fcell":
        first, third = np.full(cols, 1.5), (col * 0.37 - 2).astype(np.float32)
        fourth = col // 3
    else:
        first, third, fourth = col, col * 0.001 + 1e10, col // 3
    nulls = np.full(cols, np.nan)
    rows = [first, nulls, third, fourth, col // 3 * 70000]
    values = np.array(rows, dtype=np.float64)
    values[2, col % 4 == 0] = np.nan
    return values


def read(name, env):
    return np.array(garray.array(name, null=np.nan, dtype=np.float64, env=env))


def resample(values, map_region, region):
    """Nearest neighbor resampling of values to region, as the library does

    A cell of the region gets the value of the map cell containing its
    center, cells outside of the map are null.
    """
    rows, cols = values.shape
    ns_res = (map_region["n"] - map_region["s"]) / rows
    ew_res = (map_region["e"] - map_region["w"]) / cols
    y = region["n"] - (np.arange(region["rows"]) + 0.5) * region["nsres"]
    x = region["w"] + (np.arange(region["cols"]) + 0.5) * region["ewres"]
    map_rows = np.floor((map_region["n"] - y) / ns_res).astype(int)
    map_cols = np.floor((x - map_region["w"]) / ew_res).astype(int)
    out = np.full((region["rows"], region["cols"]), np.nan)
    for i, r in enumerate(map_rows):
        if not 0 <= r < rows:
            continue
        inside = (map_cols >= 0) & (map_cols < cols)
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


def check_rows_compressed(mapset, cols, compress_nulls):
    """Check that the rows which should be compressed at cols are compressed

    Rows which compression would not make smaller are stored raw, so this
    checks that the round trip reaches the decompression code.
    """
    rows = stored_rows(mapset / "cell" / f"cell_{cols}", ROWS)
    # Rows 2, 4 and 5 have runs for RLE. A CELL row starts with its bytes
    # per value.
    for row in rows[1], rows[3], rows[4]:
        assert len(row) < 1 + row[0] * cols
    if compress_nulls == "1":
        for name in EXPRESSIONS:
            path = mapset / "cell_misc" / f"{name}_{cols}" / "nullcmpr"
            for row in stored_rows(path, ROWS):
                assert len(row) < (cols + 7) // 8


@pytest.mark.parametrize("compress_nulls", ["0", "1"])
@pytest.mark.parametrize("compressor", ["NONE", "RLE", "ZSTD"])
def test_write_read_round_trip(session, compressor, compress_nulls):
    """Values written with each compressor are read back unchanged"""
    env = session.env.copy()
    env["GRASS_COMPRESS_NULLS"] = compress_nulls
    if compressor != "NONE":
        env["GRASS_COMPRESSOR"] = compressor
    tools = Tools(session=session, env=env)
    gisenv = gs.gisenv(env=env)
    mapset = Path(gisenv["GISDBASE"], gisenv["LOCATION_NAME"], gisenv["MAPSET"])
    for cols in WIDTHS:
        tools.g_region(n=ROWS, s=0, w=0, e=cols, res=1)
        names = [f"{name}_{cols}" for name in EXPRESSIONS]
        tools.r_mapcalc(
            expression="\n".join(
                f"{name} = {expression}"
                for name, expression in zip(names, EXPRESSIONS.values(), strict=True)
            )
        )
        if compressor == "NONE":
            tools.r_compress(map=names, flags="u")
        # map|type|compressor|compressed nulls; FP maps do not use RLE
        info = tools.r_compress(map=names, flags="g").text.splitlines()
        for name, line in zip(EXPRESSIONS, info, strict=True):
            used = "ZLIB" if compressor == "RLE" and name != "cell" else compressor
            assert line.split("|")[2:] == [
                used,
                "YES" if compress_nulls == "1" else "NO",
            ]
        if compressor != "NONE" and cols == WIDTHS[-1]:
            check_rows_compressed(mapset, cols, compress_nulls)
        for name in EXPRESSIONS:
            np.testing.assert_array_equal(
                read(f"{name}_{cols}", env),
                expected_values(name, cols),
                err_msg=f"{name}_{cols}",
            )


def test_read_resampled(session):
    """Reading in finer, coarser and shifted regions resamples correctly"""
    env = session.env
    tools = Tools(session=session)
    cols = 23
    tools.g_region(n=ROWS, s=0, w=0, e=cols, res=1)
    map_region = {"n": ROWS, "s": 0, "w": 0, "e": cols}
    for name, expression in EXPRESSIONS.items():
        tools.r_mapcalc(expression=f"{name} = {expression}")
    regions = [
        {"n": ROWS, "s": 0, "w": 0, "e": cols, "rows": ROWS * 3, "cols": cols * 3},
        {"n": ROWS, "s": 0, "w": 0, "e": cols, "rows": 1, "cols": 5},
        {"n": ROWS + 1.3, "s": -0.7, "w": -2.4, "e": cols + 1.6, "rows": 4, "cols": 26},
    ]
    for region in regions:
        tools.g_region(
            n=region["n"],
            s=region["s"],
            w=region["w"],
            e=region["e"],
            rows=region["rows"],
            cols=region["cols"],
        )
        region.update(gs.region(env=env))
        for name in EXPRESSIONS:
            expected = resample(expected_values(name, cols), map_region, region)
            np.testing.assert_array_equal(
                read(name, env), expected, err_msg=f"{name} {region}"
            )


WRITE_SCRIPT = """\
import sys

import numpy as np

from grass.lib.gis import G_gisinit
from grass.lib.raster import Rast_close, Rast_open_new, Rast_put_row

DTYPE = {0: np.int32, 1: np.float32, 2: np.float64}

G_gisinit("test")
name, map_type, buf_type = sys.argv[1], *map(int, sys.argv[2:])
values = np.array([[-7.75, 0.5, 3.25, 1e6 + 0.5], [1.0, -2.0, 0.0, 255.9]])
fd = Rast_open_new(name, map_type)
for row in values:
    buf = np.ascontiguousarray(row, dtype=DTYPE[buf_type])
    Rast_put_row(fd, buf.ctypes.data, buf_type)
Rast_close(fd)
"""


TYPES = {"CELL": 0, "FCELL": 1, "DCELL": 2}


# Rows given in the map type are tested by test_write_read_round_trip.
@pytest.mark.parametrize(
    ("buf_type", "map_type"),
    [(TYPES[a], TYPES[b]) for a in TYPES for b in TYPES if a != b],
    ids=[f"{a}-{b}" for a in TYPES for b in TYPES if a != b],
)
def test_write_type_conversion(session, run_library_script, map_type, buf_type):
    """Rows given in another type are converted by a C cast"""
    tools = Tools(session=session)
    tools.g_region(n=2, s=0, w=0, e=4, res=1)
    run_library_script(
        session.env, WRITE_SCRIPT, "converted", str(map_type), str(buf_type)
    )
    values = np.array([[-7.75, 0.5, 3.25, 1e6 + 0.5], [1.0, -2.0, 0.0, 255.9]])
    dtypes = [np.int32, np.float32, np.float64]
    expected = values.astype(dtypes[buf_type]).astype(dtypes[map_type])
    assert np.array_equal(read("converted", session.env), expected)
