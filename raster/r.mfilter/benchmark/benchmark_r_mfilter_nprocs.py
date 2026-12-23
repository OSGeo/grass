"""Benchmarking of r.mfilter with different numbers of threads

Applies an averaging filter (parallel type) in 3x3, 9x9, and 15x15 windows
to the elevation raster of the North Carolina sample dataset
(nc_spm_08_grass7) interpolated from 10 m to 3 m (23 million cells), with
the number of threads (nprocs) doubling from 1 up to the number of
available cores.

Run in a temporary mapset of the dataset, for example:

    grass --tmp-mapset ~/grassdata/nc_spm_08_grass7 \
        --exec python benchmark_r_mfilter_nprocs.py

Writes the results to r_mfilter_benchmark.json and a figure like the
one in the Performance section to r_mfilter_benchmark_threads.png in
the current directory.

@author Aaron Saw Min Sern
"""

import os
from pathlib import Path
from subprocess import DEVNULL

import grass.benchmark as bm
import grass.script as gs
from grass.pygrass.modules import Module

RESOLUTION = 3  # meters
SIZES = [3, 9, 15]  # cells
REPEAT = 3
ELEVATION = "benchmark_r_mfilter_elevation"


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


def averaging_filter(size):
    """Write a parallel filter averaging a size by size window and return its path"""
    row = " ".join(["1"] * size)
    path = gs.tempfile()
    Path(path).write_text(
        f"TITLE average {size}x{size}\n"
        f"MATRIX {size}\n" + "\n".join([row] * size) + "\n"
        f"DIVISOR {size * size}\n"
        "TYPE P\n",
        encoding="utf-8",
    )
    return path


def main():
    gs.run_command("g.region", raster="elevation", res=RESOLUTION, flags="a")
    interpolated = "benchmark_r_mfilter_interpolated"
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
    for size in SIZES:
        module = Module(
            "r.mfilter",
            input=ELEVATION,
            output="benchmark_r_mfilter_filtered",
            filter=averaging_filter(size),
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
        # The input and the output, both single precision with 4 bytes per
        # cell.
        result.data_size = cells * 8 / 2**20
        results.append(result)
    gs.run_command(
        "g.remove",
        type="raster",
        pattern="benchmark_r_mfilter_*",
        flags="f",
        quiet=True,
    )
    bm.save_results_to_file(results, "r_mfilter_benchmark.json")
    bm.nprocs_overview_plot(results, filename="r_mfilter_benchmark_threads.png")


if __name__ == "__main__":
    main()
