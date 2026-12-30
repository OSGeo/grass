# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later
"""Tests of the gisprompt handling of the option parser"""

import os
import shutil
import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

import grass.script as gs

MODULE = "# %module\n# % description: T\n# %end\n"
OPTION_A = "# %option\n# % key: a\n# % type: string\n# % description: A\n# %end\n"


@pytest.fixture(scope="module")
def xy_session(
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[gs.setup.SessionHandle]:
    """Active session in an XY project (scope: module)"""
    tmp_path = tmp_path_factory.mktemp("grass_session")
    project = "test_project"
    gs.create_project(tmp_path, project)
    with gs.setup.init(tmp_path / project, env=os.environ.copy()) as session:
        yield session


@pytest.fixture
def run_parser(
    xy_session: gs.setup.SessionHandle, tmp_path: Path
) -> Callable[..., subprocess.CompletedProcess[str]]:
    """Run g.parser on a script with the given arguments."""

    def run(script: str, *args: str) -> subprocess.CompletedProcess[str]:
        path = tmp_path / "t.py"
        path.write_text(script)
        g_parser = shutil.which("g.parser", path=xy_session.env["PATH"])
        assert g_parser is not None
        return subprocess.run(
            [
                g_parser,
                "-s",
                str(path),
                *args,
            ],
            env=xy_session.env,
            capture_output=True,
            text=True,
            check=False,
        )

    return run


@pytest.mark.parametrize(
    "gisprompt", ["YES", "old,cell", "x" * 100, ",".join(["x" * 100] * 3)]
)
def test_gisprompt_with_missing_or_long_parts(
    run_parser: Callable[..., subprocess.CompletedProcess[str]], gisprompt: str
) -> None:
    """A malformed gisprompt must not read or write outside its buffers."""
    option = OPTION_A.replace("# %end", f"# % gisprompt: {gisprompt}\n# %end")
    result = run_parser(MODULE + option, "a=1")
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    ("gisprompt", "used_as"),
    [
        ("old,cell,raster", "input, raster"),
        ("new,cell," + "x" * 100, "output, " + "x" * 63),
    ],
    ids=["regular", "long_description"],
)
def test_gisprompt_parts(
    run_parser: Callable[..., subprocess.CompletedProcess[str]],
    gisprompt: str,
    used_as: str,
) -> None:
    """Each part is read in full or truncated to its buffer."""
    option = OPTION_A.replace("# %end", f"# % gisprompt: {gisprompt}\n# %end")
    result = run_parser(MODULE + option, "--md-description")
    assert result.returncode == 0, result.stderr
    assert f"Used as: {used_as}" in result.stdout
    assert "x" * 64 not in result.stdout
