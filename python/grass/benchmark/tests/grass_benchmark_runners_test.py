# SPDX-FileCopyrightText: 2026 Vaclav Petras
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of measured runs and nprocs lists in grass.benchmark"""

import json
import os
import platform
import subprocess
import sys
from types import SimpleNamespace

import pytest

from grass.benchmark import benchmark_nprocs, machine_info, runners
from grass.exceptions import CalledModuleError

# Allocates and touches 300 MiB, so that it counts as resident memory.
ALLOCATE_MIB = 300
ALLOCATE = (
    f"data = bytearray({ALLOCATE_MIB} * 2**20); data[::4096] = b'x' * len(data[::4096])"
)

needs_wait4 = pytest.mark.skipif(not hasattr(os, "wait4"), reason="needs os.wait4")


class FakeModule:
    """A module which runs Python code instead of a tool."""

    def __init__(self, code, stdout=subprocess.DEVNULL):
        self.name = "fake"
        self.code = code
        self.inputs = {"stdin": SimpleNamespace(value=None)}
        self.stdout_ = stdout
        self.stderr_ = None
        self.env_ = None
        self.time = None
        self.returncode = None
        self.nprocs = None

    def make_cmd(self):
        return [sys.executable, "-c", self.code]

    def get_bash(self):
        return " ".join(self.make_cmd())

    def update(self, nprocs):
        self.nprocs = nprocs

    def run(self):
        """Run as Module.run does, with time only."""
        self.time = 1.0
        subprocess.run(self.make_cmd(), stdout=self.stdout_, check=True)


class TimedObject:
    """An object with only run and time, without a command to measure."""

    def __init__(self):
        self.time = None
        self.nprocs = []

    def update(self, nprocs):
        self.nprocs.append(nprocs)

    def run(self):
        self.time = 1.0


@pytest.fixture
def no_grass_version(monkeypatch):
    """Replace grass.script.version so that tests do not need a GRASS session."""
    monkeypatch.setattr(
        runners.gs, "version", lambda: {"version": "8.6.0dev", "revision": "abc"}
    )


@needs_wait4
@pytest.mark.usefixtures("no_grass_version")
def test_each_run_has_at_least_the_memory_of_the_tool():
    """The peak memory of a run includes what the tool allocated.

    On Linux, it can also include the peak of the process running the
    benchmark, so there is no upper bound to check.
    """
    result = benchmark_nprocs(FakeModule(ALLOCATE), "test", nprocs=[1, 2], repeat=2)
    for memory, cpu_times in zip(
        result.all_max_memory, result.all_cpu_times, strict=True
    ):
        assert len(memory) == 2
        assert all(value >= ALLOCATE_MIB for value in memory)
        assert all(value is not None for value in cpu_times)


@needs_wait4
def test_run_raises_on_failure():
    module = FakeModule("raise SystemExit(3)")
    with pytest.raises(CalledModuleError):
        runners._run(module)
    assert module.returncode == 3


def test_run_with_captured_output_is_not_measured():
    run = runners._run(FakeModule("print('x')", stdout=subprocess.PIPE))
    assert run.time == 1.0
    assert run.max_memory is None


@pytest.mark.usefixtures("no_grass_version")
def test_nprocs_list_is_sorted():
    module = TimedObject()
    result = benchmark_nprocs(module, "test", nprocs=[4, 1, 16, 4], repeat=2)
    assert result.nprocs == [1, 4, 16]
    assert sorted(module.nprocs) == [1, 1, 4, 4, 16, 16]
    assert result.all_times == [[1.0, 1.0]] * 3
    assert result.all_max_memory == [[None, None]] * 3


@pytest.mark.usefixtures("no_grass_version")
def test_runs_in_order_without_shuffle():
    module = TimedObject()
    benchmark_nprocs(module, "test", nprocs=[1, 2], repeat=2, shuffle=False)
    assert module.nprocs == [1, 1, 2, 2]


class ScalingObject(TimedObject):
    """An object which takes 8 seconds divided by nprocs."""

    def run(self):
        self.time = 8.0 / self.nprocs[-1]


@pytest.mark.usefixtures("no_grass_version")
def test_speedup_is_relative_to_smallest_nprocs():
    module = ScalingObject()
    result = benchmark_nprocs(module, "test", nprocs=[2, 8], repeat=1)
    assert result.times == [4.0, 1.0]
    assert result.speedup == [1.0, 4.0]
    assert result.efficiency == [0.5, 0.5]


@pytest.mark.parametrize(
    "arguments",
    [
        {"max_nprocs": 4, "nprocs": [1, 2]},
        {},
        {"nprocs": []},
        {"nprocs": [0, 2]},
        {"max_nprocs": 0},
    ],
)
def test_invalid_nprocs(arguments):
    module = TimedObject()
    with pytest.raises(ValueError, match="nprocs"):
        benchmark_nprocs(module, "test", **arguments)
    assert module.nprocs == []


@pytest.mark.usefixtures("no_grass_version")
def test_machine_info_has_cpu_and_no_computer_name():
    info = machine_info()
    assert "cpu" in info
    assert info["available_cpus"] >= 1
    assert platform.node() not in json.dumps(info)


def test_machine_info_without_grass_version(monkeypatch):
    def fail():
        raise OSError

    monkeypatch.setattr(runners.gs, "version", fail)
    info = machine_info()
    assert info["grass_version"] is None
    assert info["available_cpus"] >= 1
