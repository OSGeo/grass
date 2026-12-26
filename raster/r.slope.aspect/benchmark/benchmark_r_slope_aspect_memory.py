"""Benchmarking of r.slope.aspect with different memory sizes and threads

Computes slope and aspect of the elevation raster of the North Carolina
sample dataset (nc_spm_08_grass7) interpolated from 10 m to 3 m and
resampled to 1.5 m (90 million cells), with the memory option set to 0,
5, 10, 100, and 300 MB, and with the number of threads (nprocs) doubling
from 1 up to the number of available cores.

Run in a temporary mapset of the dataset, for example:

    grass --tmp-mapset ~/grassdata/nc_spm_08_grass7 \
        --exec python benchmark_r_slope_aspect_memory.py

Writes the results to r_slope_aspect_benchmark_memory.json and a figure
like the one in the Performance section to
r_slope_aspect_benchmark_memory.png in the current directory.

@author Aaron Saw Min Sern
@author Anna Petrasova
"""

import os
from subprocess import DEVNULL

import grass.benchmark as bm
import grass.script as gs
from grass.pygrass.modules import Module

RESOLUTION = 1.5  # meters
MEMORY = [0, 5, 10, 100, 300]  # MB
REPEAT = 3
ELEVATION = "benchmark_r_slope_aspect_memory_elevation"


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
    interpolated = "benchmark_r_slope_aspect_memory_interpolated"
    gs.run_command("g.region", raster="elevation", res=3, flags="a")
    gs.run_command(
        "r.resamp.interp",
        input="elevation",
        output=interpolated,
        method="bicubic",
        overwrite=True,
        quiet=True,
    )
    single = "benchmark_r_slope_aspect_memory_3m"
    # Single precision like the 10 m elevation it comes from.
    gs.mapcalc(f"{single} = float({interpolated})", overwrite=True, quiet=True)
    # Finer cells are nearest-neighbor copies of the 3 m cells.
    gs.run_command("g.region", res=RESOLUTION, flags="a")
    gs.run_command(
        "r.resample", input=single, output=ELEVATION, overwrite=True, quiet=True
    )
    return gs.region()["cells"]


def main():
    cells = prepare()
    nprocs = nprocs_values()
    results = []
    for memory in MEMORY:
        module = Module(
            "r.slope.aspect",
            elevation=ELEVATION,
            slope="benchmark_r_slope_aspect_memory_slope",
            aspect="benchmark_r_slope_aspect_memory_aspect",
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
        # The single-precision input and the two single-precision outputs,
        # each with 4 bytes per cell.
        result.data_size = cells * 12 / 2**20
        results.append(result)
    gs.run_command(
        "g.remove",
        type="raster",
        pattern="benchmark_r_slope_aspect_memory_*",
        flags="f",
        quiet=True,
    )
    bm.save_results_to_file(results, "r_slope_aspect_benchmark_memory.json")
    bm.nprocs_overview_plot(results, filename="r_slope_aspect_benchmark_memory.png")


if __name__ == "__main__":
    main()
