# MODULE:    grass.benchmark
#
# AUTHOR(S): Aaron Saw Min Sern <aaronsms u nus edu>
#            Vaclav Petras <wenzeslaus gmail com>
#
# PURPOSE:   Benchmarking for GRASS modules
#
# SPDX-FileCopyrightText: 2021 Vaclav Petras
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later


"""Basic functions for benchmarking modules"""

import os
import platform
import random
import shutil
import sys
import time
from pathlib import Path
from subprocess import PIPE
from types import SimpleNamespace

import grass.script as gs
from grass.exceptions import CalledModuleError

# Variables of the OpenMP runtime recorded with the results when they are set.
OPENMP_VARIABLES = (
    "OMP_NUM_THREADS",
    "OMP_PROC_BIND",
    "OMP_PLACES",
    "OMP_SCHEDULE",
    "OMP_DYNAMIC",
)


def _physical_cores():
    """Number of physical cores from /proc/cpuinfo, or None elsewhere."""
    try:
        text = Path("/proc/cpuinfo").read_text(encoding="utf-8")
    except OSError:
        return None
    cores = set()
    package = None
    for line in text.splitlines():
        key, _, value = line.partition(":")
        key = key.strip()
        if key == "physical id":
            package = value.strip()
        elif key == "core id":
            cores.add((package, value.strip()))
    return len(cores) or None


def _cpu_model():
    """Name of the CPU model, or an empty string when it is not known."""
    try:
        text = Path("/proc/cpuinfo").read_text(encoding="utf-8")
    except OSError:
        return platform.processor()
    for line in text.splitlines():
        key, _, value = line.partition(":")
        if key.strip() == "model name":
            return value.strip()
    return platform.processor()


def _total_memory():
    """Total physical memory in MiB, or None when it is not known."""
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**20
    except (AttributeError, ValueError, OSError):
        return None


def machine_info():
    """Describe the machine and the GRASS build which run the benchmark.

    Returns a dictionary with the CPU model, the number of physical cores
    (when known), logical CPUs, and CPUs available to this process (which
    can be fewer, e.g., in a cluster job), total memory in MiB, operating
    system, Python version, GRASS version and revision, and the OpenMP
    variables which are set. The name of the computer is not included.
    GRASS version and revision are None when they cannot be obtained, e.g.,
    outside of a GRASS session.
    """
    if hasattr(os, "sched_getaffinity"):
        available = len(os.sched_getaffinity(0))
    else:
        available = os.cpu_count()
    try:
        grass = gs.version()
    except (CalledModuleError, OSError):
        grass = {}
    return {
        "cpu": _cpu_model(),
        "physical_cores": _physical_cores(),
        "logical_cpus": os.cpu_count(),
        "available_cpus": available,
        "memory_mib": _total_memory(),
        "system": f"{platform.system()} {platform.release()}",
        "python": platform.python_version(),
        "grass_version": grass.get("version"),
        "grass_revision": grass.get("revision"),
        "openmp": {
            name: os.environ[name] for name in OPENMP_VARIABLES if name in os.environ
        },
    }


def _run(module):
    """Run the module once.

    Returns an object with *time*, *cpu_time*, and *max_memory* (seconds and
    MiB). The last two are measured only for a PyGRASS Module which does not
    read standard input or capture its output, and only on platforms with
    :py:func:`os.wait4`; otherwise, they are None and the object is run with
    its *run* method. A measured Module has only *time* and *returncode* set.

    On Linux, the peak memory of a child process starts from the peak of the
    process which started it, so *max_memory* is the larger of the tool's peak
    and the peak of the Python process running the benchmark.
    """
    if (
        not hasattr(module, "make_cmd")
        or not hasattr(os, "wait4")
        or module.inputs["stdin"].value
        or PIPE in {module.stdout_, module.stderr_}
    ):
        module.run()
        return SimpleNamespace(time=module.time, cpu_time=None, max_memory=None)
    start = time.perf_counter()
    process = gs.Popen(
        module.make_cmd(),
        stdout=module.stdout_,
        stderr=module.stderr_,
        env=module.env_,
    )
    _, status, usage = os.wait4(process.pid, 0)
    module.time = time.perf_counter() - start
    module.returncode = process.returncode = os.waitstatus_to_exitcode(status)
    if module.returncode:
        raise CalledModuleError(
            module=module.name, code=module.get_bash(), returncode=module.returncode
        )
    # The peak resident memory is in bytes on macOS, in KiB elsewhere.
    max_memory = usage.ru_maxrss / (2**20 if sys.platform == "darwin" else 2**10)
    return SimpleNamespace(
        time=module.time,
        cpu_time=usage.ru_utime + usage.ru_stime,
        max_memory=max_memory,
    )


def benchmark_single(module, label, repeat=5):
    """Benchmark module as is without changing anything.

    *module* is an instance of PyGRASS Module class or any object which
    has a *run* method which takes no arguments and executes the benchmarked code,
    and attribute *time* which is set to execution time after the *run*
    function returned. Additionally, the object should be convertible to *str*
    for printing.

    *repeat* sets how many times the each run is repeated.
    *label* is a text to add to the result (for user-facing display).

    Returns an object with attributes *time* (an average execution time),
    *all_times* (list of measured execution times),
    and *label* (the provided parameter as is).

    On Linux, the recorded peak memory of a run is at least that of the tool,
    and it is that of the process running the benchmark when that process has
    ever been larger (see :func:`benchmark_nprocs`).
    """
    machine = machine_info()
    term_size = shutil.get_terminal_size()
    if hasattr(module, "get_bash"):
        print(module.get_bash())
    else:
        print(module)

    min_avg = float("inf")

    print("\u2500" * term_size.columns)
    runs = []
    for _ in range(repeat):
        run = _run(module)
        print(f"{run.time}s")
        runs.append(run)

    avg = sum(run.time for run in runs) / repeat
    min_avg = min(avg, min_avg)
    print(f"\nResult - {avg}s")

    print("\u2500" * term_size.columns)
    print(f"Best average time - {min_avg}s\n")

    return SimpleNamespace(
        all_times=[run.time for run in runs],
        all_cpu_times=[run.cpu_time for run in runs],
        all_max_memory=[run.max_memory for run in runs],
        time=avg,
        label=label,
        machine=machine,
    )


def benchmark_nprocs(
    module, label, max_nprocs=None, repeat=5, shuffle=True, *, nprocs=None
):
    """Benchmark module using different values of nprocs.

    *module* is an instance of PyGRASS Module class or any object which
    has a *update* method taking *nprocs* as a keyword argument,
    a *run* which takes no arguments and executes the benchmarked code,
    and attribute *time* which is set to execution time after the *run*
    function returned. Additionally, the object should be convertible to *str*
    for printing.

    The module is executed for each value of nprocs. Either *nprocs* is a list
    of the values, or *max_nprocs* is used to generate a continuous range of
    integer values from 1 up to *max_nprocs*.
    *repeat* sets how many times the each run is repeated.
    So, the module will run ``len(nprocs) * repeat`` times.
    Runs are executed in random order, set *shuffle* to false if they
    need to be executed in order based on number of threads.

    The values are used in increasing order without duplicates.

    For a PyGRASS Module, the CPU time and peak memory of each run are measured
    too, on platforms which provide :py:func:`os.wait4` (Linux and macOS) and
    when the output of the module is not captured (e.g., it goes to DEVNULL).
    For a tool which runs other tools, the peak memory is that of the largest
    of them.

    On Linux, the peak memory of a child process starts from the peak of the
    process which started it. So the recorded peak memory of a run is at least
    that of the tool, and it is the peak of the Python process running the
    benchmark when that process has ever been larger, for example after
    drawing a figure or loading large arrays. To measure the tools, run the
    benchmark from a small script, and draw figures after all runs or in a
    separate process.

    *label* is a text to add to the result (for user-facing display).

    Returns an object with attributes *times* (list of average execution times),
    *all_times* (list of lists of measured execution times),
    *all_cpu_times* and *all_max_memory* (list of lists of CPU times in seconds
    and of peak memory in MiB of each run, with None where not measured),
    *speedup* and *efficiency* (parallel speedup and efficiency, relative to
    the smallest nprocs), *nprocs* (list of *nprocs* values used),
    *machine* (see :func:`machine_info`), and *label* (the provided parameter
    as is).
    """
    if (nprocs is None) == (max_nprocs is None):
        msg = "Provide either nprocs or max_nprocs"
        raise ValueError(msg)
    if nprocs is None:
        nprocs = range(1, max_nprocs + 1)
    nprocs = sorted(set(nprocs))
    if not nprocs or nprocs[0] < 1:
        msg = "nprocs needs to be a list of positive integers"
        raise ValueError(msg)
    machine = machine_info()
    term_size = shutil.get_terminal_size()
    if hasattr(module, "get_bash"):
        print(module.get_bash())
    else:
        print(module)

    order = sorted(nprocs * repeat)
    if shuffle:
        random.shuffle(order)
    runs = {value: [] for value in nprocs}
    print("\u2500" * term_size.columns)
    for value in order:
        module.update(nprocs=value)
        run = _run(module)
        print(f"Run with {value} thread(s) took {run.time}s\n")
        runs[value].append(run)

    result = SimpleNamespace(nprocs=nprocs, label=label, machine=machine)
    result.all_times = [[run.time for run in runs[value]] for value in nprocs]
    result.all_cpu_times = [[run.cpu_time for run in runs[value]] for value in nprocs]
    result.all_max_memory = [
        [run.max_memory for run in runs[value]] for value in nprocs
    ]
    result.times = [sum(times) / len(times) for times in result.all_times]
    serial_avg = result.times[0]
    result.speedup = [serial_avg / avg for avg in result.times]
    result.efficiency = [
        speedup / value for speedup, value in zip(result.speedup, nprocs, strict=True)
    ]

    min_avg = min(result.times)
    best = nprocs[result.times.index(min_avg)]
    print("\u2500" * term_size.columns)
    if nprocs[0] == 1:
        print(f"\nSerial average time - {serial_avg}s")
    print(f"Best average time - {min_avg}s ({best} threads)\n")

    return result


def benchmark_resolutions(module, resolutions, label, repeat=5, nprocs=None):
    """Benchmark module using different resolutions.

    *module* is an instance of PyGRASS Module class or any object
    with attributes as specified in :func:`benchmark_nprocs`
    except that the *update* method is required only when *nprocs* is set.

    *resolutions* is a list of resolutions to set (current region is currently
    used and changed but that may change in the future).
    *repeat* sets how many times the each run is repeated.
    So, the module will run ``len(resolutions) * repeat`` times.

    *label* is a text to add to the result (for user-facing display).
    Optional *nprocs* is passed to the module if present
    (the called module does not have to support nprocs parameter).

    Returns an object with attributes *times* (list of average execution times),
    *all_times* (list of lists of measured execution times), *resolutions*
    (the provided parameter as is), *cells* (number of cells in the region),
    and *label* (the provided parameter as is).

    On Linux, the recorded peak memory of a run is at least that of the tool,
    and it is that of the process running the benchmark when that process has
    ever been larger (see :func:`benchmark_nprocs`).
    """
    machine = machine_info()
    term_size = shutil.get_terminal_size()
    if hasattr(module, "get_bash"):
        print(module.get_bash())
    else:
        print(module)

    avg_times = []
    all_times = []
    all_cpu_times = []
    all_max_memory = []
    n_cells = []
    for resolution in resolutions:
        gs.run_command("g.region", res=resolution)
        region = gs.region()
        n_cells.append(region["cells"])
        print("\u2500" * term_size.columns)
        print(f"Benchmark with resolution {resolution}...\n")
        runs = []
        for _ in range(repeat):
            if nprocs:
                module.update(nprocs=nprocs)
            run = _run(module)
            print(f"{run.time}s")
            runs.append(run)

        avg = sum(run.time for run in runs) / repeat
        avg_times.append(avg)
        all_times.append([run.time for run in runs])
        all_cpu_times.append([run.cpu_time for run in runs])
        all_max_memory.append([run.max_memory for run in runs])
        print(f"\nResult - {avg}s")

    return SimpleNamespace(
        all_times=all_times,
        all_cpu_times=all_cpu_times,
        all_max_memory=all_max_memory,
        times=avg_times,
        resolutions=resolutions,
        cells=n_cells,
        label=label,
        machine=machine,
    )
