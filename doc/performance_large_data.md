---
description: Performance and large data processing
---

# Performance and large data processing

Many GRASS tools can use several CPU cores, and many can use a set amount
of memory. This page explains the **nprocs** and **memory** options that
these tools share, how to set their defaults for a session, and how to
use them when several tools run at once or on a cluster. The manual of
each tool shows its scaling in a Performance section.

## Parallel processing

Many tools can use several CPU cores at once and have the **nprocs**
option to set the number of threads. Some tools, such as the temporal
tools and *v.geometry*, run several processes instead of threads.

### Values of the nprocs option

- `nprocs=0` is the default of most tools. It uses all available
  cores. Some tools have another default when it suits the tool better.
  The default is shown with the **nprocs** option of each tool.
- A negative value tells how many cores to leave free: `nprocs=-2` on 16
  cores uses 14 cores and leaves 2 free.
- Available cores are the cores the tool may run on, as set by taskset,
  a Slurm job, or `docker --cpuset-cpus`. A CPU quota, as set by
  `docker --cpus` or a Kubernetes CPU limit, does not lower that count,
  so `nprocs=0` uses every core of the machine. With a CPU quota, such
  as in a Docker container, give **nprocs** explicitly, or set `NPROCS`
  once (see [Session defaults for threads and
  memory](#session-defaults-for-threads-and-memory)).

In some cases, a tool uses a different number of threads than these
rules give:

- In tools that use OpenMP threads, `nprocs=0` follows the
  `OMP_NUM_THREADS` variable when it is set. Some cluster jobs set it
  to 1. On a cluster, give **nprocs** explicitly. Setting or unsetting
  `OMP_NUM_THREADS` works too.
- Most raster tools with **nprocs** run on one thread when a raster
  mask is present. They say so only in verbose mode (`--verbose`).
- Tools that use threads need GRASS built with OpenMP. Without it, the
  tool runs on one thread, and **nprocs** greater than 1 gives a warning.

### Choosing the number of threads

The Performance section of each tool shows run time and speedup by
number of threads or processes on one machine. The first few threads
give the largest gain. How far the speedup keeps growing depends on the
tool, its parameters, the size of the data, and the machine. Measure on
a sample of your own data when it matters. The benchmark scripts that
made the figures are in the source code of each tool, linked at the end
of its manual page.

### Running several tools at once

Running several tools at the same time, each with part of the cores,
often finishes a batch of work sooner than running them one after
another, each with all cores. The gain is largest for tools whose
speedup levels off early. Often these tools compute little for each
cell, so reading and writing the rasters takes about as long as the
computation that runs in parallel. For example, four runs of
*r.slope.aspect*, each with a quarter of the cores, finished in about
half the time that the four runs took one after another. When the
speedup keeps growing with more cores, as for *r.geomorphon* in the
figure below, running side by side saves less time.

![Four runs of a tool started side by side, each with 8 of the 32 cores,
take 0.97 of the time of running them one after another for
r.geomorphon, 0.55 for r.slope.aspect, and 0.69 for r.mapcalc. When each
run gets all 32 cores, the four runs take 0.96 of the time for
r.geomorphon, 0.92 for r.slope.aspect, and 1.52 for
r.mapcalc.](performance_side_by_side.png)

**Figure: Four runs at once, relative to one after another.**
*Time until the last of 4 runs of each tool ends, divided by 4 times the
time of one run with all cores. Below 1, the batch finishes sooner than
running the tools one after another. Median of 3 batches, with the range
as a line, on a node with 2× Intel Xeon Gold 6130 (32 cores), with the
data on the node's own disk.*

Generally, keep the sum of **nprocs** of the runs at or below the number
of cores. When each run uses all cores, the runs compete for them.
Depending on the tool and the machine, this costs little or makes the
batch take longer than running the tools one after another.

Tools that write attribute data of vector maps, such as *v.to.db* or
*v.what.rast*, write to the [SQLite database](grass-sqlite.md) of the
mapset by default, and SQLite lets only one process write to a database
at a time. When several processes write to one database at the same
time, updates can be lost with only a warning. Run such tools in
parallel in separate mapsets, one per process, or give each vector map
its own database before creating the maps:

<!-- markdownlint-disable MD046 -->
=== "Command line"

    ```sh
    db.connect driver=sqlite database='$GISDBASE/$LOCATION_NAME/$MAPSET/vector/$MAP/sqlite.db'
    ```

=== "Python (grass.tools)"

    ```python
    tools = Tools()
    tools.db_connect(
        driver="sqlite",
        database="$GISDBASE/$LOCATION_NAME/$MAPSET/vector/$MAP/sqlite.db",
    )
    ```

=== "Python (grass.script)"

    ```python
    gs.run_command(
        "db.connect",
        driver="sqlite",
        database="$GISDBASE/$LOCATION_NAME/$MAPSET/vector/$MAP/sqlite.db",
    )
    ```
<!-- markdownlint-enable MD046 -->

Then tools that write to different maps can run in parallel in one
mapset. Maps created before this change keep using the database of the
mapset.

Some cluster jobs and launchers set `OMP_PROC_BIND` and `OMP_PLACES`.
Tools that run several processes at once, such as the temporal tools,
need these variables unset when the processes they start use OpenMP.
With these variables set, each of those processes puts its threads on
the same first cores, so the processes compete for those cores while
the other cores stay idle. The same applies when several tools that use
OpenMP run at the same time.

<!-- markdownlint-disable MD046 -->
=== "Command line"

    ```sh
    unset OMP_PROC_BIND OMP_PLACES
    ```

=== "Python (grass.tools)"

    ```python
    import os

    # A copy of the environment, used only by the tool calls made with
    # `tools`. To change it for the whole process, remove the variables
    # from os.environ instead.
    env = os.environ.copy()
    env.pop("OMP_PROC_BIND", None)
    env.pop("OMP_PLACES", None)
    tools = Tools(env=env)
    ```

=== "Python (grass.script)"

    ```python
    import os

    os.environ.pop("OMP_PROC_BIND", None)
    os.environ.pop("OMP_PLACES", None)
    ```
<!-- markdownlint-enable MD046 -->

## Memory

Tools with a **memory** option use it to size their buffers, such as
the cache for raster rows. The value is in MB, and the default is
300 MB. A larger value can make a tool faster when enough memory is
available. Some tools accept `memory=0`, which uses as little memory
as possible. In some tools, memory grows with the number of threads,
because each thread keeps its own buffers. A tool uses some memory
beyond what the option sets, so set **memory** below the memory of the
machine, job, or container. Each tool that runs at the same time uses
its own **memory**. Where the Performance section of a tool shows the
peak memory, it is for the data size given in its caption.

## Session defaults for threads and memory

Two settings of the session change the defaults of the **nprocs** and
**memory** options:

- `NPROCS` sets the default of **nprocs**. Tools with their own
  default, such as *r.sun* and most temporal tools, keep it.
- `MEMORYMB` sets the default of **memory**.

<!-- markdownlint-disable MD046 -->
=== "Command line"

    ```sh
    g.gisenv set="NPROCS=12"
    g.gisenv set="MEMORYMB=6000"
    ```

=== "Python (grass.tools)"

    ```python
    tools = Tools()
    tools.g_gisenv(set="NPROCS=12")
    tools.g_gisenv(set="MEMORYMB=6000")
    ```

=== "Python (grass.script)"

    ```python
    gs.run_command("g.gisenv", set="NPROCS=12")
    gs.run_command("g.gisenv", set="MEMORYMB=6000")
    ```
<!-- markdownlint-enable MD046 -->

Each tool takes them as the default value of its option, so `--help`
and the tool's dialog show that value, such as `nprocs=12` in the
example above. A value given to the tool still takes precedence.

An interactive session started with `grass` keeps the settings for the
next session. Later sessions started with `grass --exec` use them too,
but changes made in these sessions are not kept. A session started from
Python with `grass.script.setup.init()` does not use the kept settings,
and its changes last only until it ends. This may change in future
versions. To be sure of the values in a script, set them in the script
or give them to the tools.

## On a cluster (HPC)

On a cluster, everything above applies, and the job sets the limits.
A job requests a number of cores and an amount of memory, and on a busy
cluster, smaller requests often start sooner. The figure of each tool
helps to size the request: it shows how many cores are worth using,
often fewer than a whole node. It is best to give **nprocs** and
**memory** explicitly, for the tools that have these options, because
some jobs set `OMP_NUM_THREADS` to 1 (see [Values of the nprocs
option](#values-of-the-nprocs-option)). For example, on clusters that
use Slurm, the number of cores of the job is in the
`SLURM_CPUS_PER_TASK` variable when the job asks for them with
`--cpus-per-task`:

<!-- markdownlint-disable MD046 -->
=== "Command line"

    ```sh
    r.neighbors input=elevation output=smoothed size=9 nprocs="$SLURM_CPUS_PER_TASK"
    ```

=== "Python (grass.tools)"

    ```python
    import os

    nprocs = int(os.environ["SLURM_CPUS_PER_TASK"])
    tools = Tools()
    tools.r_neighbors(input="elevation", output="smoothed", size=9, nprocs=nprocs)
    ```

=== "Python (grass.script)"

    ```python
    import os

    nprocs = int(os.environ["SLURM_CPUS_PER_TASK"])
    gs.run_command(
        "r.neighbors", input="elevation", output="smoothed", size=9, nprocs=nprocs
    )
    ```
<!-- markdownlint-enable MD046 -->

If the job sets `OMP_PROC_BIND` or `OMP_PLACES`, see [Running several
tools at once](#running-several-tools-at-once).

## See also

- [GRASS variables](variables.md), including `NPROCS` and `MEMORYMB`
- *[g.gisenv](g.gisenv.md)*
