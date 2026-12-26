"""Benchmarking of r.texture with different numbers of threads

Computes contrast in 3x3, 7x7, and 11x11 windows on the elevation raster
of the North Carolina sample dataset (nc_spm_08_grass7) interpolated from
10 m to 3 m and averaged to 6 m (5.6 million cells), with the number of
threads (nprocs) doubling from 1 up to the number of available cores.

Run in a temporary mapset of the dataset, for example:

    grass --tmp-mapset ~/grassdata/nc_spm_08_grass7 \
        --exec python benchmark_rtexture_window.py

Writes the results to r_texture_benchmark.json and a figure like the
one in the Performance section to r_texture_benchmark_threads.png in
the current directory.

@author Aaron Saw Min Sern
        Chung-Yuan Liang
"""

import os
from subprocess import DEVNULL

import grass.benchmark as bm
import grass.script as gs
from grass.pygrass.modules import Module

RESOLUTION = 6  # meters
SIZES = [3, 7, 11]  # cells
REPEAT = 3
ELEVATION = "benchmark_r_texture_elevation"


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


def prepare():
    """Create the input raster and return its number of cells"""
    gs.run_command("g.region", raster="elevation", res=3, flags="a")
    interpolated = "benchmark_r_texture_interpolated"
    gs.run_command(
        "r.resamp.interp",
        input="elevation",
        output=interpolated,
        method="bicubic",
        overwrite=True,
        quiet=True,
    )
    single = "benchmark_r_texture_3m"
    # Single precision like the 10 m elevation it comes from.
    gs.mapcalc(f"{single} = float({interpolated})", overwrite=True, quiet=True)
    gs.run_command("g.region", res=RESOLUTION, flags="a")
    # The average is double precision.
    gs.run_command(
        "r.resamp.stats",
        input=single,
        output=ELEVATION,
        method="average",
        overwrite=True,
        quiet=True,
    )
    return gs.region()["cells"]


def main():
    cells = prepare()
    nprocs = nprocs_values()
    results = []
    for size in SIZES:
        module = Module(
            "r.texture",
            input=ELEVATION,
            output="benchmark_r_texture",
            method="contrast",
            size=size,
            overwrite=True,
            run_=False,
            stdout_=DEVNULL,
            stderr_=DEVNULL,
        )
        result = bm.benchmark_nprocs(
            module,
            label=f"{size}\N{MULTIPLICATION SIGN}{size} window",
            nprocs=nprocs,
            repeat=REPEAT,
        )
        result.short_label = f"{size}\N{MULTIPLICATION SIGN}{size}"
        # The double-precision input with 8 bytes per cell and the
        # single-precision output with 4 bytes per cell.
        result.data_size = cells * 12 / 2**20
        results.append(result)
    gs.run_command(
        "g.remove",
        type="raster",
        pattern="benchmark_r_texture*",
        flags="f",
        quiet=True,
    )
    bm.save_results_to_file(results, "r_texture_benchmark.json")
    bm.nprocs_overview_plot(results, filename="r_texture_benchmark_threads.png")


if __name__ == "__main__":
    main()
