"""Benchmarking of r.mapcalc with different numbers of threads

Computes three expressions of increasing cost per cell (one operation, eight
arithmetic operations, and six math functions) on two synthetic rasters of
20,000 by 20,000 cells, with the number of threads (nprocs) doubling from
1 up to 8 or the number of available cores, whichever is lower. On the
machine measured for the manual, the best speedup was with 4 to 8
threads, and 32 and 64 threads were slower than one.

Run in a temporary mapset of a projected or XY project, for example:

    grass --tmp-mapset ~/grassdata/nc_spm_08_grass7 \
        --exec python benchmark_rmapcalc.py

Writes the results to r_mapcalc_benchmark.json and a figure like the one
in the Performance section to r_mapcalc_benchmark_threads.png in the
current directory.

@author Chung-Yuan Liang, 2025
"""

import os
from subprocess import DEVNULL

import grass.benchmark as bm
import grass.script as gs
from grass.pygrass.modules import Module

SIDE = 20_000  # cells
MAX_NPROCS = 8
REPEAT = 3
# Label, short label for the memory bars, and expression of inputs a and b.
EXPRESSIONS = [
    ("1 operation", "1 op.", "{a} + {b}"),
    ("8 operations", "8 op.", "({a} + {b} - 2 * {b} + {a} * {b} - {a} / {b}) / 2"),
    (
        "6 math functions",
        "6 func.",
        (
            "sqrt({a} * {a} + {b} * {b}) * sin({a} / 50) + exp(-{b} / 100)"
            " + log({a}) * cos({b} / 30) + atan({a}, {b})"
        ),
    ),
]
PREFIX = "benchmark_r_mapcalc"


def nprocs_values():
    """Powers of two up to MAX_NPROCS or the number of available cores"""
    if hasattr(os, "sched_getaffinity"):
        cores = len(os.sched_getaffinity(0))
    else:
        cores = os.cpu_count() or 1
    cores = min(cores, MAX_NPROCS)
    values = []
    nprocs = 1
    while nprocs < cores:
        values.append(nprocs)
        nprocs *= 2
    values.append(cores)
    return values


def main():
    gs.run_command("g.region", n=SIDE, s=0, e=SIDE, w=0, res=1)
    # Two smooth floating-point rasters with values from 100 to 300.
    for name, a, b in [("a", 50, 70), ("b", 31, 113)]:
        gs.run_command(
            "r.mapcalc",
            expression=(
                f"{PREFIX}_{name} = float(sin(row() / {a}) * cos(col() / {b}) * 100 + 200)"
            ),
            overwrite=True,
            quiet=True,
        )
    cells = gs.region()["cells"]
    nprocs = nprocs_values()
    results = []
    for label, short_label, expression in EXPRESSIONS:
        expression = expression.format(a=f"{PREFIX}_a", b=f"{PREFIX}_b")
        module = Module(
            "r.mapcalc",
            expression=f"{PREFIX}_output = {expression}",
            overwrite=True,
            run_=False,
            stdout_=DEVNULL,
            stderr_=DEVNULL,
        )
        result = bm.benchmark_nprocs(module, label=label, nprocs=nprocs, repeat=REPEAT)
        result.short_label = short_label
        # The two inputs with 4 bytes per cell and the output, which is in
        # double precision (8 bytes) when the expression has math functions.
        output_type = gs.raster_info(f"{PREFIX}_output")["datatype"]
        result.data_size = cells * (8 + (8 if output_type == "DCELL" else 4)) / 2**20
        results.append(result)
    gs.run_command(
        "g.remove", type="raster", pattern=f"{PREFIX}_*", flags="f", quiet=True
    )
    bm.save_results_to_file(results, "r_mapcalc_benchmark.json")
    bm.nprocs_overview_plot(results, filename="r_mapcalc_benchmark_threads.png")


if __name__ == "__main__":
    main()
