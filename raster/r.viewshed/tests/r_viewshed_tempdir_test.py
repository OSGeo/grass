# SPDX-FileCopyrightText: 2027 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later
"""Tests of temporary directory handling in r.viewshed"""

import os
from pathlib import Path

import pytest

import grass.script as gs
from grass.tools import Tools


@pytest.fixture
def session(tmp_path):
    """Active session in an XY project with an elevation raster"""
    project = tmp_path / "xy_test"
    gs.create_project(project)
    with (
        gs.setup.init(project, env=os.environ.copy()) as grass_session,
        Tools(session=grass_session) as tools,
    ):
        tools.g_region(s=0, n=200, w=0, e=200, res=1)
        tools.r_mapcalc(expression="elevation = row() + col()")
        yield grass_session


def list_temporary_directories(session):
    """Return all directories in the .tmp directory of the current mapset"""
    gisenv = gs.gisenv(env=session.env)
    mapset = Path(gisenv["GISDBASE"], gisenv["LOCATION_NAME"], gisenv["MAPSET"])
    return {path for path in (mapset / ".tmp").rglob("*") if path.is_dir()}


# The raster does not fit into 1 MB, so memory=1 triggers external memory mode.
@pytest.mark.parametrize("memory", [500, 1])
def test_no_temporary_directory_left(session, memory):
    """Check that no directory is left behind in either memory mode"""
    before = list_temporary_directories(session)
    Tools(session=session).r_viewshed(
        input="elevation", output="viewshed", coordinates=(100, 100), memory=memory
    )
    assert list_temporary_directories(session) == before


def test_user_directory_is_kept(session, tmp_path):
    """Check that a directory provided by the user is not removed"""
    directory = tmp_path / "user_directory"
    directory.mkdir()
    user_file = directory / "file.txt"
    user_file.touch()
    Tools(session=session).r_viewshed(
        input="elevation",
        output="viewshed",
        coordinates=(100, 100),
        memory=1,
        directory=directory,
    )
    assert user_file.exists()
