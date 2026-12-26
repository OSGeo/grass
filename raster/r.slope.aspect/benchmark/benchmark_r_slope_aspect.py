"""Benchmarking of r.slope.aspect with different numbers of threads

Computes slope and aspect of the elevation raster of the North Carolina
sample dataset (nc_spm_08_grass7) interpolated from 10 m to 3 m and
resampled to 1.5 and 0.75 m (23, 90, and 360 million cells), with the
number of threads (nprocs) doubling from 1 up to the number of available
cores.

Run in a temporary mapset of the dataset, for example:

    grass --tmp-mapset ~/grassdata/nc_spm_08_grass7 \
        --exec python benchmark_r_slope_aspect.py

Writes the results to r_slope_aspect_benchmark.json and a figure like the
one in the Performance section to r_slope_aspect_benchmark_threads.png in
the current directory. The largest input is 1.4 GB uncompressed.

@author Aaron Saw Min Sern
"""

import os
from subprocess import DEVNULL

import grass.benchmark as bm
import grass.script as gs
from grass.pygrass.modules import Module

RESOLUTIONS = [3, 1.5, 0.75]  # meters
REPEAT = 3
ELEVATION = "benchmark_r_slope_aspect_elevation"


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
    """Create the 3 m elevation raster"""
    interpolated = "benchmark_r_slope_aspect_interpolated"
    gs.run_command("g.region", raster="elevation", res=RESOLUTIONS[0], flags="a")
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
    nprocs = nprocs_values()
    results = []
    for resolution in RESOLUTIONS:
        gs.run_command("g.region", raster=ELEVATION, res=resolution, flags="a")
        cells = gs.region()["cells"]
        elevation = ELEVATION
        if resolution != RESOLUTIONS[0]:
            # Finer cells are nearest-neighbor copies of the 3 m cells.
            elevation = f"{ELEVATION}_{cells}"
            gs.run_command(
                "r.resample",
                input=ELEVATION,
                output=elevation,
                overwrite=True,
                quiet=True,
            )
        module = Module(
            "r.slope.aspect",
            elevation=elevation,
            slope="benchmark_r_slope_aspect_slope",
            aspect="benchmark_r_slope_aspect_aspect",
            overwrite=True,
            run_=False,
            stdout_=DEVNULL,
            stderr_=DEVNULL,
        )
        result = bm.benchmark_nprocs(
            module,
            label=f"{cells / 1e6:.0f}M cells",
            nprocs=nprocs,
            repeat=REPEAT,
        )
        result.short_label = f"{cells / 1e6:.0f}M"
        # The single-precision input and the two single-precision outputs,
        # each with 4 bytes per cell.
        result.data_size = cells * 12 / 2**20
        results.append(result)
    gs.run_command(
        "g.remove",
        type="raster",
        pattern="benchmark_r_slope_aspect_*",
        flags="f",
        quiet=True,
    )
    bm.save_results_to_file(results, "r_slope_aspect_benchmark.json")
    bm.nprocs_overview_plot(results, filename="r_slope_aspect_benchmark_threads.png")


if __name__ == "__main__":
    main()
