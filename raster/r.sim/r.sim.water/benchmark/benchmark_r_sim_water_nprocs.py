"""Benchmarking of r.sim.water with different numbers of threads

Runs r.sim.water on the elevation raster of the North Carolina sample
dataset (nc_spm_08_grass7) interpolated from 10 m to 3 m and averaged to
6 m and 12 m, with the number of threads (nprocs) doubling from 1 up to
the number of available cores. Otherwise r.sim.water runs with its
defaults, so the number of walkers (twice the number of cells) and the
number of iterations grow with finer resolution.

Run in a temporary mapset of the dataset, for example:

    grass --tmp-mapset ~/grassdata/nc_spm_08_grass7 \
        --exec python benchmark_r_sim_water_nprocs.py

Each run is a separate process. Its wall time, CPU time, and peak memory
are appended as one JSON line to r_sim_water_benchmark.jsonl in the
current directory. The order of the thread counts alternates between
repeats. With one thread, a run at 3 m took 22 minutes on an
Intel Xeon Platinum 8462Y+.

@author Vaclav Petras
"""

import json
import os
import subprocess
import time

import grass.script as gs

# Resolutions in meters, each 3 m or a multiple of it, and the number of
# repeats.
RESOLUTIONS = [12, 6, 3]
REPEAT = 3
OUTPUT = "r_sim_water_benchmark.jsonl"


def available_cores():
    if hasattr(os, "sched_getaffinity"):
        return len(os.sched_getaffinity(0))
    return os.cpu_count()


def nprocs_values():
    cores = available_cores()
    values = []
    nprocs = 1
    while nprocs < cores:
        values.append(nprocs)
        nprocs *= 2
    values.append(cores)
    return values


def interpolate():
    """Interpolate the 10 m elevation to 3 m"""
    gs.run_command("g.region", raster="elevation", res=3, flags="a")
    gs.run_command(
        "r.resamp.interp",
        input="elevation",
        output="benchmark_r_sim_water_3m",
        method="bicubic",
        overwrite=True,
        quiet=True,
    )


def prepare(resolution):
    """Set the region and create the elevation, dx, and dy rasters"""
    elevation = "benchmark_r_sim_water_elevation"
    gs.run_command("g.region", raster="benchmark_r_sim_water_3m")
    if resolution == 3:
        gs.run_command(
            "g.copy",
            raster=("benchmark_r_sim_water_3m", elevation),
            overwrite=True,
            quiet=True,
        )
    else:
        gs.run_command("g.region", res=resolution, flags="a")
        gs.run_command(
            "r.resamp.stats",
            input="benchmark_r_sim_water_3m",
            output=elevation,
            method="average",
            overwrite=True,
            quiet=True,
        )
    gs.run_command(
        "r.slope.aspect",
        elevation=elevation,
        dx="benchmark_r_sim_water_dx",
        dy="benchmark_r_sim_water_dy",
        flags="e",
        overwrite=True,
        quiet=True,
    )
    return gs.region()["cells"]


def run(command, label, cells, nprocs, repeat):
    """Run the command in a new process and record its time and memory"""
    start = time.perf_counter()
    process = subprocess.Popen([*command, f"nprocs={nprocs}"])
    _, status, usage = os.wait4(process.pid, 0)
    process.returncode = os.waitstatus_to_exitcode(status)
    record = {
        "size": label,
        "cells": cells,
        "nprocs": nprocs,
        "repeat": repeat,
        "wall": time.perf_counter() - start,
        "cpu": usage.ru_utime + usage.ru_stime,
        # Linux reports the peak resident memory in KiB.
        "maxrss_mib": usage.ru_maxrss / 1024,
        "rc": process.returncode,
    }
    print(json.dumps(record), flush=True)
    with open(OUTPUT, "a", encoding="utf-8") as file:
        file.write(json.dumps(record) + "\n")
    if process.returncode:
        msg = f"{command[0]} failed with nprocs={nprocs}"
        raise RuntimeError(msg)


def main():
    nprocs = nprocs_values()
    interpolate()
    for resolution in RESOLUTIONS:
        cells = prepare(resolution)
        command = [
            "r.sim.water",
            "elevation=benchmark_r_sim_water_elevation",
            "dx=benchmark_r_sim_water_dx",
            "dy=benchmark_r_sim_water_dy",
            "depth=benchmark_r_sim_water_depth",
            "seed=1",
            "--overwrite",
            "--quiet",
        ]
        for repeat in range(REPEAT):
            order = nprocs if repeat % 2 == 0 else nprocs[::-1]
            for value in order:
                run(command, f"{resolution} m", cells, value, repeat)
    gs.run_command(
        "g.remove",
        type="raster",
        pattern="benchmark_r_sim_water_*",
        flags="f",
        quiet=True,
    )


if __name__ == "__main__":
    main()
