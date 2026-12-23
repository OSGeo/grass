"""Benchmarking of r.neighbors with different memory options and threads

Computes the average in a 9x9 window on the elevation raster of the North
Carolina sample dataset (nc_spm_08_grass7) interpolated from 10 m to 3 m
(23 million cells), with the memory option set to 0, 5, 10, 100, and
300 MB, and the number of threads (nprocs) doubling from 1 up to the
number of available cores.

Run in a temporary mapset of the dataset, for example:

    grass --tmp-mapset ~/grassdata/nc_spm_08_grass7 \
        --exec python benchmark_r_neighbors_memory.py

Writes the results to r_neighbors_benchmark_memory.json and a figure to
r_neighbors_benchmark_memory.png in the current directory.

@author Aaron Saw Min Sern
"""

import os
from subprocess import DEVNULL

import grass.benchmark as bm
import grass.script as gs
from grass.pygrass.modules import Module

RESOLUTION = 3  # meters
SIZE = 9  # cells
MEMORY = [0, 5, 10, 100, 300]  # MB
REPEAT = 3
ELEVATION = "benchmark_r_neighbors_elevation"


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
    gs.run_command("g.region", raster="elevation", res=RESOLUTION, flags="a")
    interpolated = "benchmark_r_neighbors_interpolated"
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
    for memory in MEMORY:
        module = Module(
            "r.neighbors",
            input=ELEVATION,
            output="benchmark_r_neighbors_average",
            method="average",
            size=SIZE,
            memory=memory,
            overwrite=True,
            run_=False,
            stdout_=DEVNULL,
            stderr_=DEVNULL,
        )
        result = bm.benchmark_nprocs(
            module, label=f"memory={memory} MB", nprocs=nprocs, repeat=REPEAT
        )
        result.short_label = f"{memory} MB"
        # The single-precision input with 4 bytes per cell and the
        # double-precision output with 8 bytes per cell.
        result.data_size = cells * 12 / 2**20
        results.append(result)
    gs.run_command(
        "g.remove",
        type="raster",
        pattern="benchmark_r_neighbors_*",
        flags="f",
        quiet=True,
    )
    bm.save_results_to_file(results, "r_neighbors_benchmark_memory.json")
    bm.nprocs_overview_plot(results, filename="r_neighbors_benchmark_memory.png")


if __name__ == "__main__":
    main()
