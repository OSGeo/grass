# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test coverage collection and path mapping for installed Python tools."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

coverage = pytest.importorskip("coverage", minversion="7.10.6")
ROOT = Path(__file__).resolve().parents[2]


def test_installed_scripts_in_subprocesses(tmp_path):
    """Keep child hits on source files through both coverage combines."""
    source = tmp_path / "src"
    install = tmp_path / "install"
    files = {
        "scripts/g.example": "scripts/g.example/g.example.py",
        "scripts/t.example.py": "temporal/t.example/t.example.py",
        "etc/python/grass/example.py": "python/grass/example.py",
        "etc/d.mon/render_cmd.py": "display/d.mon/render_cmd.py",
        "etc/r.in.wms/srs.py": "scripts/r.in.wms/srs.py",
        "lib/example.py": "lib/example.py",
        "scripts/helper.py": "scripts/helper.py",
    }
    for installed, original in files.items():
        for path in (install / installed, source / original):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("value = 1\n", encoding="utf-8")

    runner = source / "runner.py"
    runner.write_text(
        "import subprocess, sys\n"
        "for script in sys.argv[1:]:\n"
        "    subprocess.run([sys.executable, script], cwd='..', check=True)\n",
        encoding="utf-8",
    )
    # Isolate this run from coverage measuring the test suite itself.
    env = {k: v for k, v in os.environ.items() if not k.startswith("COVERAGE_")}
    env.update(
        INITIAL_PWD=str(source),
        INITIAL_GISBASE=str(install),
        COVERAGE_RCFILE=str(ROOT / ".coveragerc"),
    )

    def run(*args):
        subprocess.run([sys.executable, *args], cwd=source, env=env, check=True)

    run("-m", "coverage", "run", runner, *(install / name for name in files))
    run("-m", "coverage", "combine")
    run(ROOT / "utils/coverage_mapper.py")
    run("-m", "coverage", "combine")

    data = coverage.CoverageData(basename=str(source / ".coverage"))
    data.read()
    expected = {source / original for original in files.values()}
    assert {Path(name) for name in data.measured_files()} == expected | {runner}
    for original in expected:
        assert data.lines(str(original)) == [1]
    assert data.lines(str(runner))
