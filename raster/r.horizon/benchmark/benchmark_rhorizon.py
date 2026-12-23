"""Benchmarking of r.horizon with different numbers of threads

Computes horizon angles in 4 directions (step of 90 degrees) up to 1 km in
the raster mode on the elevation raster of the North Carolina sample
dataset (nc_spm_08_grass7) interpolated from 10 m to 3 m and averaged to
12 and 6 m (1.4, 5.6, and 23 million cells), with the number of threads
(nprocs) doubling from 1 up to the number of available cores.

Run in a temporary mapset of the dataset, for example:

    grass --tmp-mapset ~/grassdata/nc_spm_08_grass7 \
        --exec python benchmark_rhorizon.py

Writes the results to r_horizon_benchmark.json and a figure like the
one in the Performance section to r_horizon_benchmark_threads.png in
the current directory.

@author Chung-Yuan Liang, 2024
"""

import os
from subprocess import DEVNULL

import grass.benchmark as bm
import grass.script as gs
from grass.pygrass.modules import Module

RESOLUTIONS = [12, 6, 3]  # meters
STEP = 90  # degrees, which gives 4 directions
REPEAT = 3
ELEVATION = "benchmark_r_horizon_elevation"
BYTES_PER_CELL = {"CELL": 4, "FCELL": 4, "DCELL": 8}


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


def cells_label(cells):
    """Number of cells rounded to millions or thousands"""
    if cells >= 1e7:
        return f"{cells / 1e6:.0f}M cells"
    if cells >= 1e6:
        return f"{cells / 1e6:.2g}M cells"
    return f"{cells / 1e3:.0f}k cells"


def prepare_3m():
    """Create the elevation raster at 3 m and return its name"""
    gs.run_command("g.region", raster="elevation", res=3, flags="a")
    interpolated = "benchmark_r_horizon_interpolated"
    gs.run_command(
        "r.resamp.interp",
        input="elevation",
        output=interpolated,
        method="bicubic",
        overwrite=True,
        quiet=True,
    )
    elevation_3m = "benchmark_r_horizon_3m"
    # Single precision like the 10 m elevation it comes from.
    gs.mapcalc(f"{elevation_3m} = float({interpolated})", overwrite=True, quiet=True)
    return elevation_3m


def prepare(elevation_3m, resolution):
    """Create the input raster at the resolution and return its number of cells"""
    gs.run_command("g.region", raster=elevation_3m, res=resolution, flags="a")
    if resolution == 3:
        gs.run_command(
            "g.copy", raster=(elevation_3m, ELEVATION), overwrite=True, quiet=True
        )
    else:
        # The average is double precision.
        gs.run_command(
            "r.resamp.stats",
            input=elevation_3m,
            output=ELEVATION,
            method="average",
            overwrite=True,
            quiet=True,
        )
    return gs.region()["cells"]


def main():
    elevation_3m = prepare_3m()
    nprocs = nprocs_values()
    results = []
    for resolution in RESOLUTIONS:
        cells = prepare(elevation_3m, resolution)
        module = Module(
            "r.horizon",
            elevation=ELEVATION,
            output="benchmark_r_horizon",
            direction=0,
            step=STEP,
            maxdistance=1000,
            overwrite=True,
            run_=False,
            stdout_=DEVNULL,
            stderr_=DEVNULL,
        )
        label = cells_label(cells)
        result = bm.benchmark_nprocs(module, label=label, nprocs=nprocs, repeat=REPEAT)
        result.short_label = label.removesuffix(" cells")
        # The input, double precision at 12 and 6 m and single precision at
        # 3 m, and the single-precision outputs, one per direction.
        input_bytes = BYTES_PER_CELL[gs.raster_info(ELEVATION)["datatype"]]
        result.data_size = cells * (input_bytes + 4 * 360 // STEP) / 2**20
        results.append(result)
    gs.run_command(
        "g.remove",
        type="raster",
        pattern="benchmark_r_horizon*",
        flags="f",
        quiet=True,
    )
    bm.save_results_to_file(results, "r_horizon_benchmark.json")
    bm.nprocs_overview_plot(results, filename="r_horizon_benchmark_threads.png")


if __name__ == "__main__":
    main()
