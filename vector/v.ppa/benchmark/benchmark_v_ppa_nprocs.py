"""Benchmarking of v.ppa with different numbers of threads

Computes Ripley's K function (method=k) for 10,000, 30,000, and 100,000
random points in a 100 by 100 km region, with the number of threads
(nprocs) doubling from 1 up to the number of available cores.
A full run takes several hours, most of it for 100,000 points with one
and two threads.

Run in a temporary mapset of any projected project, for example:

    grass --tmp-mapset ~/grassdata/nc_spm_08_grass7 \
        --exec python benchmark_v_ppa_nprocs.py

Writes the results to v_ppa_benchmark.json and a figure like the one in
the Performance section to v_ppa_benchmark_threads.png in the current
directory.
"""

import os
from subprocess import DEVNULL

import grass.benchmark as bm
import grass.script as gs
from grass.pygrass.modules import Module

POINT_COUNTS = [10_000, 30_000, 100_000]
REPEAT = 3
POINTS = "benchmark_v_ppa_points"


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
    gs.run_command("g.region", n=100000, s=0, e=100000, w=0, res=100)
    nprocs = nprocs_values()
    results = []
    for count in POINT_COUNTS:
        gs.run_command(
            "v.random",
            output=POINTS,
            npoints=count,
            seed=1,
            overwrite=True,
            quiet=True,
        )
        module = Module(
            "v.ppa",
            input=POINTS,
            method="k",
            format="json",
            run_=False,
            stdout_=DEVNULL,
            stderr_=DEVNULL,
        )
        result = bm.benchmark_nprocs(
            module, label=f"{count:,} points", nprocs=nprocs, repeat=REPEAT
        )
        result.short_label = f"{count // 1000}k"
        results.append(result)
    gs.run_command("g.remove", type="vector", name=POINTS, flags="f", quiet=True)
    bm.save_results_to_file(results, "v_ppa_benchmark.json")
    bm.nprocs_overview_plot(results, filename="v_ppa_benchmark_threads.png")


if __name__ == "__main__":
    main()
