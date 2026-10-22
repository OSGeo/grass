"""Tests of writing and reading raster rows (encode and decode of rows)

Maps of each type are written with every compressor, with compressed and
uncompressed null files, and with widths around the 8-cell boundary of the
null bitstream, and then read back in the map's region and in regions which
resample the map. The values read are compared with values computed with
NumPy, so the tests do not depend on another reader.
"""

import os
import subprocess
import sys

import numpy as np
import pytest

import grass.script as gs
from grass.script import array as garray
from grass.tools import Tools

NULL = -999999.0
ROWS = 3
WIDTHS = [1, 8, 9]

# Row 1 has small values (1 byte per CELL), row 2 only nulls, row 3 large
# values (4 bytes per CELL) with some nulls.
EXPRESSIONS = {
    "cell": "if(row() == 2, null(), if(row() == 1, col() % 5, "
    "if(col() % 4 == 0, null(), col() * 1000003 - 5000000)))",
    "fcell": "if(row() == 2, null(), if(row() == 1, float(1.5), "
    "if(col() % 4 == 0, null(), float(col() * 0.37 - 2))))",
    "dcell": "if(row() == 2, null(), if(row() == 1, double(col()), "
    "if(col() % 4 == 0, null(), col() * 0.001 + 10000000000.0)))",
}


def expected_values(name, cols):
    """Values of the maps of EXPRESSIONS, nulls as NULL, rows and cols from 1"""
    col = np.arange(1, cols + 1)
    rows = []
    for row in range(1, ROWS + 1):
        if row == 2:
            values = np.full(cols, NULL)
        elif name == "cell":
            values = col % 5 if row == 1 else col * 1000003 - 5000000
        elif name == "fcell":
            values = (
                np.full(cols, 1.5)
                if row == 1
                else (col * 0.37 - 2).astype(np.float32).astype(np.float64)
            )
        else:
            values = col.astype(np.float64) if row == 1 else col * 1e-3 + 1e10
        values = np.asarray(values, dtype=np.float64)
        if row == 3:
            values[col % 4 == 0] = NULL
        rows.append(values)
    return np.array(rows)


def read(name, env):
    return np.array(garray.array(name, null=NULL, dtype=np.float64, env=env))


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
    out = np.full((region["rows"], region["cols"]), NULL)
    for i, r in enumerate(map_rows):
        if not 0 <= r < rows:
            continue
        inside = (map_cols >= 0) & (map_cols < cols)
        out[i, inside] = values[r, map_cols[inside]]
    return out


@pytest.mark.parametrize("compress_nulls", ["0", "1"])
@pytest.mark.parametrize("compressor", ["NONE", "RLE", "ZLIB", "LZ4", "BZIP2", "ZSTD"])
def test_write_read_round_trip(session, compressor, compress_nulls):
    """Values written with each compressor are read back unchanged"""
    env = session.env.copy()
    env["GRASS_COMPRESS_NULLS"] = compress_nulls
    if compressor != "NONE":
        env["GRASS_COMPRESSOR"] = compressor
    tools = Tools(session=session, env=env)
    for cols in WIDTHS:
        tools.g_region(n=ROWS, s=0, w=0, e=cols, res=1)
        for name, expression in EXPRESSIONS.items():
            tools.r_mapcalc(expression=f"{name}_{cols} = {expression}")
            if compressor == "NONE":
                tools.r_compress(map=f"{name}_{cols}", flags="u")
            # map|type|compressor|compressed nulls; FP maps do not use RLE
            info = tools.r_compress(map=f"{name}_{cols}", flags="g").text
            used = "ZLIB" if compressor == "RLE" and name != "cell" else compressor
            assert info.split("|")[2:] == [
                used,
                "YES" if compress_nulls == "1" else "NO",
            ]
            assert np.array_equal(
                read(f"{name}_{cols}", env), expected_values(name, cols)
            ), f"{name}_{cols}"


@pytest.mark.parametrize("compressor", ["RLE", "ZSTD"])
def test_read_resampled(session, compressor):
    """Reading in finer, coarser and shifted regions resamples correctly"""
    env = session.env.copy()
    env["GRASS_COMPRESSOR"] = compressor
    tools = Tools(session=session, env=env)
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
            assert np.array_equal(read(name, env), expected), (name, region)


WRITE_SCRIPT = """\
import sys

import numpy as np

from grass.lib.gis import G_gisinit
from grass.lib.raster import (
    Rast_close,
    Rast_open_c_new_uncompressed,
    Rast_open_fp_new_uncompressed,
    Rast_open_new,
    Rast_put_row,
    Rast_set_fp_type,
)

DTYPE = {0: np.int32, 1: np.float32, 2: np.float64}

G_gisinit("test")
name, map_type, buf_type, uncompressed = sys.argv[1], *map(int, sys.argv[2:])
values = np.array([[-7.75, 0.5, 3.25, 1e6 + 0.5], [1.0, -2.0, 0.0, 255.9]])
if uncompressed and map_type == 0:
    fd = Rast_open_c_new_uncompressed(name)
elif uncompressed:
    Rast_set_fp_type(map_type)
    fd = Rast_open_fp_new_uncompressed(name)
else:
    fd = Rast_open_new(name, map_type)
for row in values:
    buf = np.ascontiguousarray(row, dtype=DTYPE[buf_type])
    Rast_put_row(fd, buf.ctypes.data, buf_type)
Rast_close(fd)
"""


@pytest.mark.parametrize("uncompressed", [0, 1])
@pytest.mark.parametrize("map_type", [0, 1, 2], ids=["CELL", "FCELL", "DCELL"])
@pytest.mark.parametrize("buf_type", [0, 1, 2], ids=["CELL", "FCELL", "DCELL"])
def test_write_type_conversion(session, tmp_path, map_type, buf_type, uncompressed):
    """Rows given in another type are converted by a C cast"""
    tools = Tools(session=session)
    tools.g_region(n=2, s=0, w=0, e=4, res=1)
    script = tmp_path / "write.py"
    script.write_text(WRITE_SCRIPT, encoding="utf-8")
    subprocess.run(
        [
            sys.executable,
            os.fspath(script),
            "converted",
            str(map_type),
            str(buf_type),
            str(uncompressed),
        ],
        env=session.env,
        check=True,
    )
    values = np.array([[-7.75, 0.5, 3.25, 1e6 + 0.5], [1.0, -2.0, 0.0, 255.9]])
    dtypes = [np.int32, np.float32, np.float64]
    expected = values.astype(dtypes[buf_type]).astype(dtypes[map_type])
    assert np.array_equal(read("converted", session.env), expected)
