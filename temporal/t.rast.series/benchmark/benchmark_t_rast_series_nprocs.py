"""Benchmarking of t.rast.series with different numbers of threads

Computes the median over a space-time raster dataset of 32 daily maps of
1000 by 1000, 2000 by 2000, and 4000 by 4000 cells (1, 4, and 16 million
cells per map), made from sine and cosine waves, with the number of
threads (nprocs) doubling from 1 up to the number of available cores.
t.rast.series passes nprocs to r.series.

Each thread of r.series opens all maps, which takes two files per map and
thread, so the 32 maps need about 64 open files per thread. The script
raises the soft limit of open files to the hard limit and leaves out the
numbers of threads which would still go over it. To run with more
threads, raise the hard limit (see Management of open file limits in the
r.series manual). The figure in the manual was made with the common limit
of 1024, which ends the lines at 12 threads.

Run in a temporary mapset of the North Carolina sample dataset
(nc_spm_08_grass7) or any projected project, for example:

    grass --tmp-mapset ~/grassdata/nc_spm_08_grass7 \
        --exec python benchmark_t_rast_series_nprocs.py

Writes the results to t_rast_series_benchmark.json and a figure like the
one in the Performance section to t_rast_series_benchmark_threads.png in
the current directory. The largest dataset is 2 GB uncompressed.
"""

import os
from subprocess import DEVNULL

import grass.benchmark as bm
import grass.script as gs
from grass.pygrass.modules import Module

try:
    import resource
except ImportError:  # Windows
    resource = None

SIDES = [1000, 2000, 4000]  # cells
MAPS = 32
REPEAT = 3
PREFIX = "benchmark_t_rast_series"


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


def open_files_limit():
    """Raise the soft limit of open files to the hard limit and return it"""
    if resource is None:
        return None
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    try:
        resource.setrlimit(resource.RLIMIT_NOFILE, (hard, hard))
    except (ValueError, OSError):
        # For example, an unlimited hard limit on macOS.
        return soft
    return hard


def prepare(side):
    """Create the maps and the dataset and return the cells per map"""
    gs.run_command("g.region", n=side, s=0, e=side, w=0, res=1)
    names = []
    for i in range(MAPS):
        name = f"{PREFIX}_{side}_{i}"
        gs.mapcalc(
            f"{name} = float(sin(row() / {50 + i}) * cos(col() / {70 + i}) * 100 + 200)",
            overwrite=True,
            quiet=True,
        )
        names.append(name)
    gs.run_command(
        "t.create",
        type="strds",
        temporaltype="absolute",
        output=PREFIX,
        title=PREFIX,
        description=PREFIX,
        overwrite=True,
        quiet=True,
    )
    gs.run_command(
        "t.register",
        type="raster",
        input=PREFIX,
        maps=names,
        start="2000-01-01",
        increment="1 day",
        flags="i",
        overwrite=True,
        quiet=True,
    )
    return gs.region()["cells"]


def main():
    nprocs = nprocs_values()
    limit = open_files_limit()
    if limit is not None and limit != resource.RLIM_INFINITY:
        # Two files per map and thread, and a few more for the process.
        too_many = [value for value in nprocs if 2 * MAPS * value + 16 > limit]
        if too_many:
            print(f"Leaving out nprocs {too_many} over the open files limit {limit}")
            nprocs = [value for value in nprocs if value not in too_many]
    results = []
    for side in SIDES:
        cells = prepare(side)
        module = Module(
            "t.rast.series",
            input=PREFIX,
            output=f"{PREFIX}_output",
            method="median",
            overwrite=True,
            run_=False,
            stdout_=DEVNULL,
            stderr_=DEVNULL,
        )
        label = f"{cells / 1e6:g}M cells"
        result = bm.benchmark_nprocs(module, label=label, nprocs=nprocs, repeat=REPEAT)
        result.short_label = f"{cells / 1e6:g}M"
        # The single-precision maps with 4 bytes per cell.
        result.data_size = MAPS * cells * 4 / 2**20
        results.append(result)
    gs.run_command("t.remove", inputs=PREFIX, flags="df", quiet=True)
    gs.run_command(
        "g.remove", type="raster", pattern=f"{PREFIX}_*", flags="f", quiet=True
    )
    bm.save_results_to_file(results, "t_rast_series_benchmark.json")
    bm.nprocs_overview_plot(results, filename="t_rast_series_benchmark_threads.png")


if __name__ == "__main__":
    main()
