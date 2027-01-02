# SPDX-FileCopyrightText: 2027 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test that r.terraflow cleans up its temporary directory"""

import os
from pathlib import Path

import pytest

import grass.script as gs
from grass.tools import Tools


@pytest.fixture
def session(tmp_path):
    """Session in a new project with a small bumpy elevation raster"""
    project = tmp_path / "test"
    gs.create_project(project)
    with gs.setup.init(project, env=os.environ.copy()) as grass_session:
        tools = Tools(session=grass_session)
        tools.g_region(n=100, s=0, e=100, w=0, res=1)
        tools.r_mapcalc(
            expression="elevation = "
            "float(round(10 * sin(row() * 7) + 10 * cos(col() * 11)))"
        )
        yield grass_session


def run_terraflow(session, **kwargs):
    """Run r.terraflow with all its required outputs"""
    Tools(session=session).r_terraflow(
        elevation="elevation",
        filled="filled",
        direction="direction",
        swatershed="swatershed",
        accumulation="accumulation",
        tci="tci",
        **kwargs,
    )


def test_temporary_directory_removed(session):
    """Check that no temporary directory is left in the mapset"""
    run_terraflow(session)
    gisenv = gs.gisenv(env=session.env)
    tmp = Path(gisenv["GISDBASE"]) / gisenv["LOCATION_NAME"] / gisenv["MAPSET"] / ".tmp"
    # Tools create temporary directories inside .tmp/<hostname>.
    assert [path for path in tmp.glob("*/*") if path.is_dir()] == []


def test_user_directory_kept(session, tmp_path):
    """Check that a directory provided by the user is not removed"""
    directory = tmp_path / "streams"
    directory.mkdir()
    user_file = directory / "keep.txt"
    user_file.touch()
    run_terraflow(session, directory=directory)
    assert user_file.exists()
