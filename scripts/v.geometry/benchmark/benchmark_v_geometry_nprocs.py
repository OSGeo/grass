"""Benchmarking of v.geometry with different numbers of processes

Computes two and five area metrics of a grid of 400 by 400 squares, and
three line metrics of 1 m contour lines of the elevation raster of the
North Carolina sample dataset (nc_spm_08_grass7) interpolated from 10 m
to 3 m, with 1, 2, 4, and 8 processes (nprocs). v.geometry runs one
v.to.db per metric, so it uses at most as many processes as there are
metrics. Making the contours takes several minutes.

Run in a temporary mapset of the dataset with the OpenMP variables
OMP_PROC_BIND and OMP_PLACES unset, as in the runs for the manual, for
example:

    env -u OMP_PROC_BIND -u OMP_PLACES \
        grass --tmp-mapset ~/grassdata/nc_spm_08_grass7 \
        --exec python benchmark_v_geometry_nprocs.py

Writes the results to v_geometry_benchmark.json and a figure like the one
in the Performance section to v_geometry_benchmark_threads.png in the
current directory.
"""

from subprocess import DEVNULL

import grass.benchmark as bm
import grass.script as gs
from grass.pygrass.modules import Module

NPROCS = [1, 2, 4, 8]
REPEAT = 3
GRID_SIZE = 400  # squares in each direction
RESOLUTION = 3  # meters
CONTOUR_STEP = 1  # meters
AREA_METRICS = ["area", "perimeter", "compactness", "fractal_dimension", "bbox"]
# start and end are left out: v.geometry merges them under the same keys.
LINE_METRICS = ["length", "sinuosity", "azimuth"]
GRID = "benchmark_v_geometry_grid"
ELEVATION = "benchmark_v_geometry_elevation"
CONTOURS = "benchmark_v_geometry_contours"


def benchmark(label, short_label, **kwargs):
    module = Module(
        "v.geometry",
        format="json",
        run_=False,
        stdout_=DEVNULL,
        stderr_=DEVNULL,
        **kwargs,
    )
    result = bm.benchmark_nprocs(module, label=label, nprocs=NPROCS, repeat=REPEAT)
    result.short_label = short_label
    return result


def main():
    gs.run_command("g.region", n=1000, s=0, e=1000, w=0, res=1)
    gs.run_command(
        "v.mkgrid",
        map=GRID,
        grid=f"{GRID_SIZE},{GRID_SIZE}",
        overwrite=True,
        quiet=True,
    )
    gs.run_command("g.region", raster="elevation", res=RESOLUTION, flags="a")
    gs.run_command(
        "r.resamp.interp",
        input="elevation",
        output=f"{ELEVATION}_double",
        method="bicubic",
        overwrite=True,
        quiet=True,
    )
    # Single precision, as the elevation used for the manual.
    gs.mapcalc(f"{ELEVATION} = float({ELEVATION}_double)", overwrite=True, quiet=True)
    gs.run_command(
        "r.contour",
        input=ELEVATION,
        output=f"{CONTOURS}_level",
        step=CONTOUR_STEP,
        overwrite=True,
        quiet=True,
    )
    # r.contour gives all lines of a level the same category, and v.geometry
    # reports by category, so give each line its own.
    gs.run_command(
        "v.category",
        input=f"{CONTOURS}_level",
        output=f"{CONTOURS}_nocat",
        option="del",
        cat=-1,
        type="line",
        overwrite=True,
        quiet=True,
    )
    gs.run_command(
        "v.category",
        input=f"{CONTOURS}_nocat",
        output=CONTOURS,
        option="add",
        type="line",
        overwrite=True,
        quiet=True,
    )
    lines = gs.vector_info_topo(CONTOURS)["lines"]
    print(f"{lines} contour lines (10,554 for the manual)")
    results = [
        benchmark(
            "2 area metrics",
            "2 area",
            map=GRID,
            metric=AREA_METRICS[:2],
        ),
        benchmark(
            "5 area metrics",
            "5 area",
            map=GRID,
            metric=AREA_METRICS,
        ),
        benchmark(
            "3 line metrics",
            "3 line",
            map=CONTOURS,
            type="line",
            metric=LINE_METRICS,
        ),
    ]
    gs.run_command(
        "g.remove",
        type="raster,vector",
        pattern="benchmark_v_geometry_*",
        flags="f",
        quiet=True,
    )
    bm.save_results_to_file(results, "v_geometry_benchmark.json")
    bm.nprocs_overview_plot(
        results, filename="v_geometry_benchmark_threads.png", unit="process"
    )


if __name__ == "__main__":
    main()
