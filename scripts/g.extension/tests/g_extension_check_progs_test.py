# SPDX-License-Identifier: GPL-2.0-or-later
"""Test the check for the programs which build addons from source"""

import importlib.util
from pathlib import Path

import pytest

import grass.script as gs
from grass.exceptions import ScriptError


@pytest.fixture(scope="module")
def g_extension():
    """The g.extension script imported as a module"""
    path = Path(__file__).parents[1] / "g.extension.py"
    spec = importlib.util.spec_from_file_location("g_extension", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def checked_programs(g_extension, monkeypatch, cmake_build, missing=()):
    """Run the check and return the programs it asked for

    The build system of GRASS and the presence of the programs are replaced,
    so the test does not depend on how GRASS and the machine are set up.
    """
    checked = []

    def find_program(prog, *args, **kwargs):
        checked.append(prog)
        return prog not in missing

    monkeypatch.setattr(gs, "find_program", find_program)
    monkeypatch.setattr(
        g_extension.RuntimePaths, "is_cmake_build", property(lambda self: cmake_build)
    )
    monkeypatch.setattr(g_extension, "MAKE", "make")
    g_extension.check_progs()
    return checked


@pytest.mark.parametrize(
    ("cmake_build", "expected"),
    [(True, {"cmake", "git"}), (False, {"make", "git"})],
)
def test_programs_checked(g_extension, monkeypatch, cmake_build, expected):
    """The current list of checked programs, which has no compiler in it"""
    assert set(checked_programs(g_extension, monkeypatch, cmake_build)) == expected


@pytest.mark.parametrize(("cmake_build", "missing"), [(True, "cmake"), (False, "make")])
def test_missing_program(g_extension, monkeypatch, cmake_build, missing):
    """A missing program ends with a message naming it"""
    previous = gs.set_raise_on_error(True)
    try:
        with pytest.raises(ScriptError, match=f"'{missing}' required"):
            checked_programs(g_extension, monkeypatch, cmake_build, missing=[missing])
    finally:
        gs.set_raise_on_error(previous)
