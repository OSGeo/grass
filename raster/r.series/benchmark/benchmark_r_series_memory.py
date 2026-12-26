"""Benchmarking of r.series with different memory sizes and threads

Computes the average over 24 single-precision rasters of 6000 by 6000
cells (36 million cells each), made from sine and cosine waves, with the
memory option set to 0, 5, 10, 100, and 300 MB and the number of threads
(nprocs) doubling from 1 up to the number of available cores. The inputs
are the same as in benchmark_r_series.py.

Each thread opens all inputs, which takes two files per input and thread,
so the 24 inputs need about 50 open files per thread. The script raises
the soft limit of open files to the hard limit and leaves out the numbers
of threads which would still go over it. To run with more threads, raise
the hard limit (see Management of open file limits in the manual).

Run in a temporary mapset of the North Carolina sample dataset
(nc_spm_08_grass7) or any projected project, for example:

    grass --tmp-mapset ~/grassdata/nc_spm_08_grass7 \
        --exec python benchmark_r_series_memory.py

Writes the results to r_series_benchmark_memory.json and a figure like the
one in the Performance section to r_series_benchmark_memory.png in the
current directory. The inputs are 3.5 GB uncompressed.

@author Aaron Saw Min Sern
@author Anna Petrasova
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

SIDE = 6000  # cells
MAPS = 24
MEMORY = [0, 5, 10, 100, 300]  # MB
REPEAT = 3
PREFIX = "benchmark_r_series"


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


def main():
    nprocs = nprocs_values()
    limit = open_files_limit()
    if limit is not None and limit != resource.RLIM_INFINITY:
        # Two files per input and thread, and a few more for the process.
        too_many = [value for value in nprocs if 2 * MAPS * value + 16 > limit]
        if too_many:
            print(f"Leaving out nprocs {too_many} over the open files limit {limit}")
            nprocs = [value for value in nprocs if value not in too_many]
    gs.run_command("g.region", n=SIDE, s=0, e=SIDE, w=0, res=1)
    names = []
    for i in range(MAPS):
        name = f"{PREFIX}_input_{i}"
        gs.mapcalc(
            f"{name} = float(sin(row() / {50 + i}) * cos(col() / {70 + i}) * 100 + {i})",
            overwrite=True,
            quiet=True,
        )
        names.append(name)
    cells = gs.region()["cells"]
    results = []
    for memory in MEMORY:
        module = Module(
            "r.series",
            input=names,
            output=f"{PREFIX}_output",
            method="average",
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
        # The single-precision inputs with 4 bytes per cell.
        result.data_size = MAPS * cells * 4 / 2**20
        results.append(result)
    gs.run_command(
        "g.remove", type="raster", pattern=f"{PREFIX}_*", flags="f", quiet=True
    )
    bm.save_results_to_file(results, "r_series_benchmark_memory.json")
    bm.nprocs_overview_plot(results, filename="r_series_benchmark_memory.png")


if __name__ == "__main__":
    main()
