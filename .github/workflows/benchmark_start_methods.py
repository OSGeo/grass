"""Compare t.rast.mapcalc and t.rast.extract before and after the use of workers.

Temporary CI helper. Run it in a GRASS session on the machine to measure:

    grass --tmp-project XY --exec python benchmark_start_methods.py

It must be started in a clone of the repository. The modules mapcalc.py and
extract.py as they were at the commit OLD_REF, before the tools were started
directly, are fetched with git. The installed copies (the version to test) are
replaced by the old ones, using each available multiprocessing start method in
turn, and put back at the end. All variants are run in turns, so that they are
measured under the same conditions.

The environment variables BENCH_MAPS, BENCH_REPS and BENCH_NPROCS (a list
separated by spaces) set the number of maps, of repetitions and the values of
the nprocs parameter.
"""

from __future__ import annotations

import multiprocessing
import os
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path

import grass.script as gs
import grass.temporal as tgis
from grass.exceptions import CalledModuleError

MAPS = int(os.environ.get("BENCH_MAPS", "60"))
REPS = int(os.environ.get("BENCH_REPS", "3"))
NPROCS = [int(value) for value in os.environ.get("BENCH_NPROCS", "1 4").split()]

TOOLS = {
    "mapcalc": ("t.rast.mapcalc", "inputs"),
    "extract": ("t.rast.extract", "input"),
}
CONTEXT_CALL = "ctx = _get_multiprocessing_context()"


def read(path):
    return Path(path).read_text(encoding="utf-8")


def git_old_module(ref, name):
    result = subprocess.run(
        ["git", "show", f"FETCH_HEAD:python/grass/temporal/{name}.py"],
        check=True,
        capture_output=True,
        encoding="utf-8",
    )
    return result.stdout


def with_start_method_variable(text, name):
    """Make the old module take its start method from BENCH_START."""
    assert CONTEXT_CALL in text, f"{name}.py is not the version with workers"
    text = text.replace(
        CONTEXT_CALL, 'ctx = multiprocessing.get_context(os.environ["BENCH_START"])'
    )
    # Insert after the first import line, which follows any __future__ import.
    index = text.index("\nimport ") + 1
    return text[:index] + "import multiprocessing\nimport os\n" + text[index:]


def create_strds(name, count):
    names = [f"{name.lower()}{i}" for i in range(1, count + 1)]
    expressions = "\n".join(f"{m} = {i}" for i, m in enumerate(names, 1))
    gs.write_command("r.mapcalc", file="-", stdin=expressions, quiet=True)
    gs.run_command(
        "t.create", type="strds", output=name, title=name, description=name, quiet=True
    )
    gs.run_command(
        "t.register",
        flags="i",
        type="raster",
        input=name,
        maps=",".join(names),
        start="2001-01-01",
        increment="1 day",
        quiet=True,
    )


def run_tool(tool, nprocs, env, strds):
    """Run the tool on a space-time dataset and return seconds and return code."""
    module, input_option = TOOLS[tool]
    options = {
        input_option: strds,
        "expression": f"{strds} * 2",
        "output": f"{strds}_{tool}",
        "basename": f"{strds.lower()}{tool[0]}",
    }
    start = time.perf_counter()
    returncode = 0
    try:
        gs.run_command(
            module, nprocs=nprocs, overwrite=True, quiet=True, env=env, **options
        )
    except CalledModuleError as error:
        returncode = getattr(error, "returncode", 1) or 1
    return time.perf_counter() - start, returncode


def registered_maps(tool, strds):
    info = gs.parse_command("t.info", flags="g", input=f"{strds}_{tool}")
    return int(info["number_of_maps"])


def summarize(results, variants, shipped):
    lines = []
    for tool in TOOLS:
        for nprocs in NPROCS:
            lines += [
                "",
                f"### {TOOLS[tool][0]}, {MAPS} maps, nprocs={nprocs}",
                "",
                "| Variant | Median (s) | Min (s) | Max (s) | Median vs shipped |",
                "|---|---|---|---|---|",
            ]
            reference = statistics.median(results[shipped, tool, nprocs])
            for variant in variants:
                times = results[variant, tool, nprocs]
                median = statistics.median(times)
                lines.append(
                    f"| {variant} | {median:.2f} | {min(times):.2f} "
                    f"| {max(times):.2f} | {median / reference:.2f}x |"
                )
    return "\n".join(lines)


def main():
    temporal_dir = Path(tgis.__file__).parent
    installed = {name: read(temporal_dir / f"{name}.py") for name in TOOLS}
    assert "gs.start_command" in installed["mapcalc"], (
        "The installed code is not the version which starts the tools directly"
    )

    ref = os.environ["OLD_REF"]
    subprocess.run(
        ["git", "fetch", "--no-tags", "--depth=1", "origin", ref], check=True
    )
    old = {
        name: with_start_method_variable(git_old_module(ref, name), name)
        for name in TOOLS
    }

    methods = multiprocessing.get_all_start_methods()
    default = multiprocessing.get_start_method()
    variants = [f"before-{method}" for method in methods] + ["after"]
    # The code before the change used the default start method on the
    # platforms where it did not force fork, such as macOS and Windows.
    shipped = f"before-{default}"
    print(f"Platform: {platform.platform()}, {os.cpu_count()} CPUs")
    print(f"Python: {sys.version}")
    print(f"Start methods: {methods}, default: {default}")
    print(f"Maps: {MAPS}, repetitions: {REPS}, nprocs: {NPROCS}")

    create_strds("A", MAPS)
    create_strds("W", 4)

    current = None

    def select(variant):
        """Install the code of the variant and return the environment to use."""
        nonlocal current
        kind = "after" if variant == "after" else "before"
        env = os.environ.copy()
        if kind != current:
            for name in TOOLS:
                text = installed[name] if kind == "after" else old[name]
                (temporal_dir / f"{name}.py").write_text(text, encoding="utf-8")
            current = kind
        if kind == "before":
            env["BENCH_START"] = variant.removeprefix("before-")
        return env

    results = {(v, t, n): [] for v in variants for t in TOOLS for n in NPROCS}
    failures = []
    try:
        # Untimed runs so that the byte code of the modules is compiled.
        for variant in variants:
            env = select(variant)
            for tool in TOOLS:
                run_tool(tool, 2, env, "W")
        for rep in range(1, REPS + 1):
            for tool in TOOLS:
                for nprocs in NPROCS:
                    for variant in variants:
                        env = select(variant)
                        seconds, returncode = run_tool(tool, nprocs, env, "A")
                        count = registered_maps(tool, "A") if returncode == 0 else 0
                        print(
                            f"RESULT,{variant},{tool},{nprocs},{rep},"
                            f"{seconds:.3f},{returncode},{count}",
                            flush=True,
                        )
                        if returncode != 0 or count != MAPS:
                            failures.append((variant, tool, nprocs, rep))
                        else:
                            results[variant, tool, nprocs].append(seconds)
    finally:
        for name in TOOLS:
            (temporal_dir / f"{name}.py").write_text(installed[name], encoding="utf-8")

    if failures:
        print(f"Failed runs (variant, tool, nprocs, repetition): {failures}")
        return 1
    summary = summarize(results, variants, shipped)
    print(summary)
    summary_file = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_file:
        with open(summary_file, "a", encoding="utf-8") as file:
            file.write(summary + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
