"""Benchmarking of r.univar with different numbers of threads

Computes basic and extended (-e) statistics of the elevation raster of the
North Carolina sample dataset (nc_spm_08_grass7), interpolated from 10 m
to 3 m and resampled to 0.75 m (360 million cells), with the number of
threads (nprocs) doubling from 1 up to the number of available cores.

Run in a temporary mapset of the dataset, for example:

    grass --tmp-mapset ~/grassdata/nc_spm_08_grass7 \
        --exec python benchmark_r_univar.py

Writes the results to r_univar_benchmark.json and a figure like the one in
the Performance section to r_univar_benchmark_threads.png in the current
directory. The input is 1.4 GB uncompressed.

@author Aaron Saw Min Sern
"""

import os
from subprocess import DEVNULL

import grass.benchmark as bm
import grass.script as gs
from grass.pygrass.modules import Module

RESOLUTION = 0.75  # meters
STATISTICS = {
    "basic statistics": ("basic", ""),
    "extended statistics (-e)": ("-e", "e"),
}
REPEAT = 3
ELEVATION = "benchmark_r_univar_elevation"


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
    interpolated = "benchmark_r_univar_interpolated"
    gs.run_command("g.region", raster="elevation", res=3, flags="a")
    gs.run_command(
        "r.resamp.interp",
        input="elevation",
        output=interpolated,
        method="bicubic",
        overwrite=True,
        quiet=True,
    )
    single = "benchmark_r_univar_3m"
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
    for label, (short_label, flags) in STATISTICS.items():
        module = Module(
            "r.univar",
            map=ELEVATION,
            flags=flags,
            run_=False,
            stdout_=DEVNULL,
            stderr_=DEVNULL,
        )
        result = bm.benchmark_nprocs(module, label=label, nprocs=nprocs, repeat=REPEAT)
        result.short_label = short_label
        # The single-precision input with 4 bytes per cell.
        result.data_size = cells * 4 / 2**20
        results.append(result)
    gs.run_command(
        "g.remove",
        type="raster",
        pattern="benchmark_r_univar_*",
        flags="f",
        quiet=True,
    )
    bm.save_results_to_file(results, "r_univar_benchmark.json")
    bm.nprocs_overview_plot(results, filename="r_univar_benchmark_threads.png")


if __name__ == "__main__":
    main()
