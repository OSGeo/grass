"""Benchmarking of r.sim.sediment with different numbers of threads

Runs r.sim.sediment on the elevation raster of the North Carolina sample
dataset (nc_spm_08_grass7) interpolated from 10 m to 3 m and averaged to
6 m and 12 m, with a constant water depth of 0.1 m, constant detachment
and transport coefficients of 0.001, no critical shear stress, and the
number of threads (nprocs) doubling from 1 up to the number of available
cores. Otherwise r.sim.sediment runs with its defaults, so the number of
walkers (twice the number of cells) and the number of iterations grow
with finer resolution.

Run in a temporary mapset of the dataset, for example:

    grass --tmp-mapset ~/grassdata/nc_spm_08_grass7 \
        --exec python benchmark_r_sim_sediment_nprocs.py

Writes the results to r_sim_sediment_benchmark.json and a figure like the
one in the Performance section to r_sim_sediment_benchmark_threads.png in
the current directory. With one thread, a run at 3 m took 12 minutes on
an Intel Xeon Platinum 8462Y+.
"""

import os
from subprocess import DEVNULL

import grass.benchmark as bm
import grass.script as gs
from grass.pygrass.modules import Module

# Resolutions in meters, each 3 m or a multiple of it.
RESOLUTIONS = [12, 6, 3]
REPEAT = 3
PREFIX = "benchmark_r_sim_sediment"
ELEVATION_3M = f"{PREFIX}_3m"
ELEVATION = f"{PREFIX}_elevation"
OUTPUT = f"{PREFIX}_flux"
INPUTS = {
    "elevation": ELEVATION,
    "water_depth": f"{PREFIX}_depth",
    "dx": f"{PREFIX}_dx",
    "dy": f"{PREFIX}_dy",
    "detachment_coeff": f"{PREFIX}_detachment",
    "transport_coeff": f"{PREFIX}_transport",
    "shear_stress": f"{PREFIX}_shear",
}
CONSTANTS = {
    "water_depth": 0.1,
    "detachment_coeff": 0.001,
    "transport_coeff": 0.001,
    "shear_stress": 0.0,
}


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


def bytes_per_cell(rasters):
    """Sum of the bytes per cell of the rasters, by their data types"""
    return sum(
        8 if gs.raster_info(name)["datatype"] == "DCELL" else 4 for name in rasters
    )


def interpolate():
    """Interpolate the 10 m elevation to 3 m"""
    interpolated = f"{PREFIX}_interpolated"
    gs.run_command("g.region", raster="elevation", res=3, flags="a")
    gs.run_command(
        "r.resamp.interp",
        input="elevation",
        output=interpolated,
        method="bicubic",
        overwrite=True,
        quiet=True,
    )
    # Single precision like the 10 m elevation it comes from.
    gs.mapcalc(f"{ELEVATION_3M} = float({interpolated})", overwrite=True, quiet=True)


def prepare(resolution):
    """Set the region and create the input rasters"""
    gs.run_command("g.region", raster=ELEVATION_3M)
    if resolution == 3:
        gs.run_command(
            "g.copy", raster=(ELEVATION_3M, ELEVATION), overwrite=True, quiet=True
        )
    else:
        gs.run_command("g.region", res=resolution, flags="a")
        gs.run_command(
            "r.resamp.stats",
            input=ELEVATION_3M,
            output=ELEVATION,
            method="average",
            overwrite=True,
            quiet=True,
        )
    gs.run_command(
        "r.slope.aspect",
        elevation=ELEVATION,
        dx=INPUTS["dx"],
        dy=INPUTS["dy"],
        flags="e",
        overwrite=True,
        quiet=True,
    )
    for key, value in CONSTANTS.items():
        gs.mapcalc(f"{INPUTS[key]} = {value}", overwrite=True, quiet=True)
    return gs.region()["cells"]


def main():
    nprocs = nprocs_values()
    interpolate()
    results = []
    for resolution in RESOLUTIONS:
        cells = prepare(resolution)
        module = Module(
            "r.sim.sediment",
            sediment_flux=OUTPUT,
            seed=1,
            overwrite=True,
            run_=False,
            stdout_=DEVNULL,
            stderr_=DEVNULL,
            **INPUTS,
        )
        millions = f"{cells / 1e6:.2g}M"
        result = bm.benchmark_nprocs(
            module, label=f"{millions} cells", nprocs=nprocs, repeat=REPEAT
        )
        result.short_label = millions
        # The seven inputs and the output, uncompressed. The constants and
        # the averaged elevation are double precision.
        rasters = [*INPUTS.values(), OUTPUT]
        result.data_size = cells * bytes_per_cell(rasters) / 2**20
        results.append(result)
    gs.run_command(
        "g.remove", type="raster", pattern=f"{PREFIX}_*", flags="f", quiet=True
    )
    bm.save_results_to_file(results, "r_sim_sediment_benchmark.json")
    bm.nprocs_overview_plot(results, filename="r_sim_sediment_benchmark_threads.png")


if __name__ == "__main__":
    main()
