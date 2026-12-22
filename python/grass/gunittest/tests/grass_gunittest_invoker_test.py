"""Test running test files one by one and in parallel

SPDX-FileCopyrightText: 2026 GRASS Development Team
SPDX-License-Identifier: GPL-2.0-or-later
"""

import argparse
import os

import pytest

import grass.script as gs
from grass.gunittest.checkers import text_to_keyvalue
from grass.gunittest.invoker import GrassTestFilesInvoker
from grass.gunittest.main import jobs_type

# The tests are plain Python scripts, so that they run fast. Each one records its
# mapset, number of threads, and when it was running.
SCRIPT = """
import os, pathlib, sys, time
start = time.time()
time.sleep(0.5)
mapset = pathlib.Path(os.environ["GISRC"]).read_text().split("MAPSET: ")[1].strip()
threads = os.environ.get("OMP_NUM_THREADS")
pathlib.Path("record.txt").write_text(f"{{mapset}} {{threads}} {{start}} {{time.time()}}")
sys.exit({returncode})
"""
NAMES = ["test_a", "test_b", "test_c", "test_fails", "test_serial"]


@pytest.fixture
def run(tmp_path, monkeypatch):
    """Return function which runs the test files and returns reporter and records"""
    project = tmp_path / "project"
    gs.create_project(project)
    testsuite = tmp_path / "src" / "module" / "testsuite"
    testsuite.mkdir(parents=True)
    for name in NAMES:
        code = SCRIPT.format(returncode=int(name == "test_fails"))
        (testsuite / f"{name}.py").write_text(code)
    monkeypatch.chdir(tmp_path / "src")
    monkeypatch.delenv("OMP_NUM_THREADS", raising=False)

    def function(jobs):
        with gs.setup.init(project, env=os.environ.copy()):
            reporter = GrassTestFilesInvoker(start_dir=".", jobs=jobs).run_in_location(
                gisdbase=str(tmp_path),
                location="project",
                location_type="nc",
                results_dir="report",
                exclude=[],
                serial=["module/testsuite/test_serial.py"],
            )
        records = {}
        for name in NAMES:
            path = tmp_path / "src" / "report" / "module" / name / "record.txt"
            mapset, threads, start, end = path.read_text().split()
            records[name] = (mapset, threads, float(start), float(end))
        summary = text_to_keyvalue(
            (tmp_path / "src" / "report" / "test_keyvalue_result.txt").read_text(),
            sep="=",
        )
        return reporter, records, summary

    return function


@pytest.mark.parametrize("jobs", [1, 4])
def test_results(run, jobs):
    """Check that results do not depend on the number of jobs"""
    reporter, records, summary = run(jobs)
    assert reporter.test_files == 5
    assert reporter.files_pass == 4
    assert reporter.files_fail == 1
    assert len({record[0] for record in records.values()}) == 5, "Mapsets not unique"
    returncodes = dict(zip(summary["names"], summary["files_returncodes"], strict=True))
    assert {name for name, code in returncodes.items() if int(code)} == {"test_fails"}


def test_serial_runs_alone(run):
    """Check that serial file starts after the others and without thread limit"""
    records = run(4)[1]
    others = [record for name, record in records.items() if name != "test_serial"]
    assert records["test_serial"][2] >= max(record[3] for record in others)
    assert records["test_serial"][1] == "None"
    assert {record[1] for record in others} == {"1"}


def test_invalid_jobs():
    """Check that invalid number of jobs is refused"""
    with pytest.raises(ValueError, match="at least 1"):
        GrassTestFilesInvoker(start_dir=".", jobs=0)
    for value in ("0", "-1", "many"):
        with pytest.raises(argparse.ArgumentTypeError):
            jobs_type(value)


def test_jobs_values():
    """Check conversion of valid command line values"""
    assert jobs_type("3") == 3
    assert jobs_type("auto") >= 1
