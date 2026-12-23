"""Benchmarking of r.resamp.interp with different numbers of threads

Interpolates the elevation raster of the North Carolina sample dataset
(nc_spm_08_grass7), interpolated from 10 m to 3 m, to 1.5 m (90 million
cells) with the bilinear, bicubic, and lanczos methods, with the number of
threads (nprocs) doubling from 1 up to the number of available cores.

Run in a temporary mapset of the dataset, for example:

    grass --tmp-mapset ~/grassdata/nc_spm_08_grass7 \
        --exec python benchmark_r_resamp_interp.py

Writes the results to r_resamp_interp_benchmark.json and a figure like the
one in the Performance section to r_resamp_interp_benchmark_threads.png in
the current directory.

@author Aaron Saw Min Sern
"""

import os
from subprocess import DEVNULL

import grass.benchmark as bm
import grass.script as gs
from grass.pygrass.modules import Module

INPUT_RESOLUTION = 3  # meters
OUTPUT_RESOLUTION = 1.5  # meters
METHODS = ["bilinear", "bicubic", "lanczos"]
REPEAT = 3
ELEVATION = "benchmark_r_resamp_interp_elevation"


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
    """Create the input raster"""
    interpolated = "benchmark_r_resamp_interp_interpolated"
    gs.run_command("g.region", raster="elevation", res=INPUT_RESOLUTION, flags="a")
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


def main():
    prepare()
    gs.run_command("g.region", res=OUTPUT_RESOLUTION, flags="a")
    cells = gs.region()["cells"]
    nprocs = nprocs_values()
    results = []
    for method in METHODS:
        module = Module(
            "r.resamp.interp",
            input=ELEVATION,
            output="benchmark_r_resamp_interp",
            method=method,
            overwrite=True,
            run_=False,
            stdout_=DEVNULL,
            stderr_=DEVNULL,
        )
        result = bm.benchmark_nprocs(module, label=method, nprocs=nprocs, repeat=REPEAT)
        result.short_label = method
        # The double-precision output with 8 bytes per cell.
        result.data_size = cells * 8 / 2**20
        results.append(result)
    gs.run_command(
        "g.remove",
        type="raster",
        pattern="benchmark_r_resamp_interp*",
        flags="f",
        quiet=True,
    )
    bm.save_results_to_file(results, "r_resamp_interp_benchmark.json")
    bm.nprocs_overview_plot(results, filename="r_resamp_interp_benchmark_threads.png")


if __name__ == "__main__":
    main()
