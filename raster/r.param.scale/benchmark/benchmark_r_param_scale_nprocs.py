"""Benchmarking of r.param.scale with different numbers of threads

Computes slope (method=slope) in 3x3, 9x9, and 19x19 windows on the
elevation raster of the North Carolina sample dataset (nc_spm_08_grass7)
interpolated from 10 m to 3 m, with the number of threads (nprocs)
doubling from 1 up to 16 or the number of available cores, whichever is
lower. Above 16 threads, the run time on the machines measured for the
manual depended on the exact thread count.

Run in a temporary mapset of the dataset, for example:

    grass --tmp-mapset ~/grassdata/nc_spm_08_grass7 \
        --exec python benchmark_r_param_scale_nprocs.py

Writes the results to r_param_scale_benchmark.json and a figure like the
one in the Performance section to r_param_scale_benchmark_threads.png in
the current directory.
"""

import os
from subprocess import DEVNULL

import grass.benchmark as bm
import grass.script as gs
from grass.pygrass.modules import Module

RESOLUTION = 3  # meters
WINDOWS = [3, 9, 19]
REPEAT = 3
MAX_NPROCS = 16
ELEVATION = "benchmark_r_param_scale_elevation"


def nprocs_values():
    """Powers of two up to MAX_NPROCS or the number of available cores"""
    if hasattr(os, "sched_getaffinity"):
        cores = len(os.sched_getaffinity(0))
    else:
        cores = os.cpu_count() or 1
    cores = min(cores, MAX_NPROCS)
    values = []
    nprocs = 1
    while nprocs < cores:
        values.append(nprocs)
        nprocs *= 2
    values.append(cores)
    return values


def main():
    gs.run_command("g.region", raster="elevation", res=RESOLUTION, flags="a")
    interpolated = "benchmark_r_param_scale_interpolated"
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
    cells = gs.region()["cells"]
    nprocs = nprocs_values()
    results = []
    for window in WINDOWS:
        module = Module(
            "r.param.scale",
            input=ELEVATION,
            output="benchmark_r_param_scale",
            method="slope",
            size=window,
            overwrite=True,
            run_=False,
            stdout_=DEVNULL,
            stderr_=DEVNULL,
        )
        result = bm.benchmark_nprocs(
            module,
            label=f"{window}\N{MULTIPLICATION SIGN}{window} window",
            nprocs=nprocs,
            repeat=REPEAT,
        )
        # The input with 4 bytes per cell and the output with 8.
        result.data_size = cells * 12 / 2**20
        result.short_label = f"{window}\N{MULTIPLICATION SIGN}{window}"
        results.append(result)
    gs.run_command(
        "g.remove",
        type="raster",
        pattern="benchmark_r_param_scale*",
        flags="f",
        quiet=True,
    )
    bm.save_results_to_file(results, "r_param_scale_benchmark.json")
    bm.nprocs_overview_plot(results, filename="r_param_scale_benchmark_threads.png")


if __name__ == "__main__":
    main()
