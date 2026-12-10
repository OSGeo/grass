"""Benchmarking of r.geomorphon with different numbers of threads

Computes landforms (forms output) with search radii of 10, 25, and 50
cells on the elevation raster of the North Carolina sample dataset
(nc_spm_08_grass7) interpolated from 10 m to 3 m, with the default memory
option and the number of threads (nprocs) doubling from 1 up to the
number of available cores.

Run in a temporary mapset of the dataset, for example:

    grass --tmp-mapset ~/grassdata/nc_spm_08_grass7 \
        --exec python benchmark_r_geomorphon.py

Writes the results to r_geomorphon_benchmark.json and a figure like the
one in the Performance section to r_geomorphon_benchmark_threads.png in
the current directory.
"""

import os
from subprocess import DEVNULL

import grass.benchmark as bm
import grass.script as gs
from grass.pygrass.modules import Module

RESOLUTION = 3  # meters
SEARCHES = [10, 25, 50]  # cells
REPEAT = 3
ELEVATION = "benchmark_r_geomorphon_elevation"


def nprocs_values():
    """Powers of two up to the number of available cores, and that number"""
    if hasattr(os, "sched_getaffinity"):
        cores = len(os.sched_getaffinity(0))
    else:
        cores = os.cpu_count()
    values = []
    nprocs = 1
    while nprocs < cores:
        values.append(nprocs)
        nprocs *= 2
    values.append(cores)
    return values


def main():
    gs.run_command("g.region", raster="elevation", res=RESOLUTION, flags="a")
    interpolated = "benchmark_r_geomorphon_interpolated"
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
    for search in SEARCHES:
        module = Module(
            "r.geomorphon",
            elevation=ELEVATION,
            forms="benchmark_r_geomorphon_forms",
            search=search,
            overwrite=True,
            run_=False,
            stdout_=DEVNULL,
            stderr_=DEVNULL,
        )
        result = bm.benchmark_nprocs(
            module, label=f"search {search} cells", nprocs=nprocs, repeat=REPEAT
        )
        result.short_label = f"{search} cells"
        # The single-precision input and the integer forms output, both with
        # 4 bytes per cell.
        result.data_size = cells * 8 / 2**20
        results.append(result)
    gs.run_command(
        "g.remove",
        type="raster",
        pattern="benchmark_r_geomorphon_*",
        flags="f",
        quiet=True,
    )
    bm.save_results_to_file(results, "r_geomorphon_benchmark.json")
    bm.nprocs_overview_plot(results, filename="r_geomorphon_benchmark_threads.png")


if __name__ == "__main__":
    main()
