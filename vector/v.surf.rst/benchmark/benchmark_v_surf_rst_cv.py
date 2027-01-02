"""Benchmarking of cross-validation in v.surf.rst with different threads

Runs cross-validation (-c flag, cvdev output) of 1,000, 2,000, and 5,000
random points in the extent of the elevation raster of the North
Carolina sample dataset (nc_spm_08_grass7) with 10 m cells, with the
number of threads (nprocs) doubling from 1 up to the number of available
cores. The value of each point is taken from the elevation interpolated
from 10 m to 3 m. Otherwise, v.surf.rst runs with its defaults. The
points are made as in benchmark_v_surf_rst.py.

Run in a temporary mapset of the dataset, for example:

    grass --tmp-mapset ~/grassdata/nc_spm_08_grass7 \
        --exec python benchmark_v_surf_rst_cv.py

Writes the results to v_surf_rst_benchmark_cv.json and a figure like the
one in the Performance section to v_surf_rst_benchmark_cv.png in the
current directory.

@author Aaron Saw Min Sern
        Chung-Yuan Liang
"""

import os
from subprocess import DEVNULL

import grass.benchmark as bm
import grass.script as gs
from grass.pygrass.modules import Module

POINTS = [1_000, 2_000, 5_000]
RESOLUTION = 10  # meters
REPEAT = 3
ELEVATION = "benchmark_v_surf_rst_elevation"
POINTS_MAP = "benchmark_v_surf_rst_points"


def nprocs_values():
    """Powers of two up to the number of available cores, and that number"""
    if hasattr(os, "sched_getaffinity"):
        cores = len(os.sched_getaffinity(0))
    else:
        cores = os.cpu_count() or 1
    values = []
    nprocs = 1
    while nprocs < cores:
        values.append(nprocs)
        nprocs *= 2
    values.append(cores)
    return values


def main():
    gs.run_command("g.region", raster="elevation", res=3, flags="a")
    interpolated = "benchmark_v_surf_rst_interpolated"
    gs.run_command(
        "r.resamp.interp",
        input="elevation",
        output=interpolated,
        method="bicubic",
        overwrite=True,
        quiet=True,
    )
    # Single precision like the 10 m elevation it comes from.
    gs.mapcalc(f"{ELEVATION} = float({interpolated})", overwrite=True, quiet=True)
    gs.run_command("g.region", raster=ELEVATION)
    gs.run_command("g.region", res=RESOLUTION, flags="a")
    nprocs = nprocs_values()
    results = []
    for count in POINTS:
        gs.run_command(
            "v.random",
            output=POINTS_MAP,
            npoints=count,
            seed=1,
            column="z",
            overwrite=True,
            quiet=True,
        )
        gs.run_command(
            "v.what.rast", map=POINTS_MAP, raster=ELEVATION, column="z", quiet=True
        )
        module = Module(
            "v.surf.rst",
            input=POINTS_MAP,
            zcolumn="z",
            cvdev="benchmark_v_surf_rst_cvdev",
            flags="c",
            overwrite=True,
            run_=False,
            stdout_=DEVNULL,
            stderr_=DEVNULL,
        )
        result = bm.benchmark_nprocs(
            module, label=f"{count:,} points", nprocs=nprocs, repeat=REPEAT
        )
        result.short_label = f"{count // 1000}k"
        results.append(result)
    gs.run_command(
        "g.remove",
        type="raster,vector",
        pattern="benchmark_v_surf_rst_*",
        flags="f",
        quiet=True,
    )
    bm.save_results_to_file(results, "v_surf_rst_benchmark_cv.json")
    bm.nprocs_overview_plot(results, filename="v_surf_rst_benchmark_cv.png")


if __name__ == "__main__":
    main()
