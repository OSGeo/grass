"""Benchmarking of r.patch with different memory sizes and numbers of threads

Patches 4 integer rasters of 10,000 by 10,000 cells (100 million cells),
each with a different pattern of holes (null cells), with the memory
option set to 0, 5, 10, 100, and 300 MB, and with the number of threads
(nprocs) doubling from 1 up to the number of available cores.

Run in a temporary mapset of any projected project, for example:

    grass --tmp-mapset ~/grassdata/nc_spm_08_grass7 \
        --exec python benchmark_r_patch_memory.py

Writes the results to r_patch_benchmark_memory.json and a figure like the
one in the Performance section to r_patch_benchmark_memory.png in the
current directory. The 4 inputs are 1.6 GB uncompressed.

@author Aaron Saw Min Sern
@author Anna Petrasova
"""

import os
from subprocess import DEVNULL

import grass.benchmark as bm
import grass.script as gs
from grass.pygrass.modules import Module

SIDE = 10000  # cells
COUNT = 4
MEMORY = [0, 5, 10, 100, 300]  # MB
REPEAT = 3
PREFIX = "benchmark_r_patch_memory_input_"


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
    """Create the input rasters and return the number of cells of each"""
    gs.run_command("g.region", n=SIDE, s=0, e=SIDE, w=0, res=1)
    for i in range(COUNT):
        # One in eight cells is null, in a different pattern in each input.
        gs.mapcalc(
            f"{PREFIX}{i} = if((row() + {i} * col()) % 8 == {i}, null(), {i})",
            overwrite=True,
            quiet=True,
        )
    return gs.region()["cells"]


def main():
    cells = prepare()
    nprocs = nprocs_values()
    results = []
    for memory in MEMORY:
        module = Module(
            "r.patch",
            input=[f"{PREFIX}{i}" for i in range(COUNT)],
            output="benchmark_r_patch_memory",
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
        # The integer inputs, each with 4 bytes per cell.
        result.data_size = COUNT * cells * 4 / 2**20
        results.append(result)
    gs.run_command(
        "g.remove",
        type="raster",
        pattern="benchmark_r_patch_memory*",
        flags="f",
        quiet=True,
    )
    bm.save_results_to_file(results, "r_patch_benchmark_memory.json")
    bm.nprocs_overview_plot(results, filename="r_patch_benchmark_memory.png")


if __name__ == "__main__":
    main()
