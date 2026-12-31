# MODULE:    grass.benchmark
#
# AUTHOR(S): Vaclav Petras <wenzeslaus gmail com>
#
# PURPOSE:   Benchmarking for GRASS modules
#
# SPDX-FileCopyrightText: 2021 Vaclav Petras
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Benchmarking for GRASS modules

This subpackage of the grass package is experimental and the API can change anytime.
When a benchmark of a tool needs more than the subpackage offers, for example an
option of a plot, the subpackage is changed together with the benchmark, typically
in the same pull request.
The API of the package is defined by what is imported in the top-level ``__init__.py``
file of the subpackage.

The functions in the Python API raise exceptions, although calls of other functions from
the grass package may call grass.script.fatal and exit
(see :func:`grass.script.core.set_raise_on_error` for changing the behavior).
This applies to the CLI interface of this subpackage too except that raised usage
exceptions originating in the CLI code result in *sys.exit* with an error message, not
traceback. Messages and other user-visible texts in this package are not translatable.

Overview figure of nprocs benchmarks
------------------------------------

:func:`nprocs_overview_plot` shows run time, speedup, and peak memory by the
number of threads (nprocs), with one line for each size of the data. It is meant
for the Performance sections of tool manuals. A benchmark script in the
``benchmark`` directory of the tool makes the runs:

.. code-block:: python

    from subprocess import DEVNULL

    import grass.benchmark as bm
    import grass.script as gs
    from grass.pygrass.modules import Module

    results = []
    for resolution in [12, 6, 3]:
        gs.run_command("g.region", raster="elevation", res=resolution)
        cells = gs.region()["cells"]
        module = Module(
            "r.slope.aspect",
            elevation="elevation",
            slope="slope",
            flags="a",  # Compute at the resolution of the region.
            overwrite=True,
            run_=False,
            stdout_=DEVNULL,
            stderr_=DEVNULL,
        )
        result = bm.benchmark_nprocs(
            module,
            label=f"{cells / 1e6:.1f}M cells",
            nprocs=[1, 2, 4, 8, 16],
            repeat=3,
        )
        # The input and the output, both with 4 bytes per cell.
        result.data_size = cells * 8 / 2**20
        results.append(result)
    bm.save_results_to_file(results, "r_slope_aspect_benchmark.json")
    bm.nprocs_overview_plot(results, filename="r_slope_aspect_benchmark_threads.png")

CPU time and peak memory of each run are measured on Linux and macOS. The results
file includes a description of the machine and
the GRASS version from :func:`machine_info`.

On Linux, the peak memory of a run is at least that of the tool, and it is
that of the process running the benchmark when that process has ever been
larger. So run the benchmark from a small script like the one above, and draw
the figure after all runs, as there, or in a separate process.

How the manual figures are made
-------------------------------

Each line of a figure is the median of 3 runs and the band around it is their
range. The runs are made on a whole node of a computing cluster, so that no
other jobs share the cores, and the caption of the figure names the CPU and the
number of cores. The data are from the North Carolina sample dataset or are
synthetic. Tools that compute little for each cell, so that reading and writing
the rasters take a large part of the time, are run with the data on an SSD.
Times on other machines differ, but the shape of the curves is a good guide.
"""

from .overview import nprocs_overview_plot
from .plots import nprocs_plot, num_cells_plot
from .results import (
    join_results,
    join_results_from_files,
    load_results,
    load_results_from_file,
    save_results,
    save_results_to_file,
)
from .runners import (
    benchmark_nprocs,
    benchmark_resolutions,
    benchmark_single,
    machine_info,
)

__all__ = [
    "benchmark_nprocs",
    "benchmark_resolutions",
    "benchmark_single",
    "join_results",
    "join_results_from_files",
    "load_results",
    "load_results_from_file",
    "machine_info",
    "nprocs_overview_plot",
    "nprocs_plot",
    "num_cells_plot",
    "save_results",
    "save_results_to_file",
]
