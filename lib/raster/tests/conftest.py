import os
import subprocess
import sys
from pathlib import Path

import pytest

import grass.script as gs
from grass.experimental import TemporaryMapsetSession
from grass.tools import Tools


@pytest.fixture(scope="module")
def session_for_module(tmp_path_factory):
    """Module-scoped session with a raster and a possible mask"""
    tmp_path = tmp_path_factory.mktemp("data") / "project"
    gs.create_project(tmp_path)
    with gs.setup.init(tmp_path, env=os.environ.copy()) as session:
        tools = Tools(session=session)
        tools.g_region(n=20, s=0, e=20, w=0, rows=20, cols=20)
        tools.r_mapcalc(expression="data = row() + col()")
        tools.r_mapcalc(expression="raster_mask = if(row() < 10, 1, null())")
        yield session


@pytest.fixture
def session(session_for_module):
    """A session in a temporary mapset"""
    with TemporaryMapsetSession(env=session_for_module.env) as session:
        yield session


@pytest.fixture(scope="session")
def run_library_script():
    """Function which runs a Python script calling the C libraries

    The function takes the environment of a session, the script, and its
    command line arguments, and returns what the script wrote to standard
    output. The script runs in its own process, so it can call G_gisinit()
    for the session, and a fatal error in the library does not end pytest.
    """

    def run(env, script, *args):
        return subprocess.run(
            [sys.executable, "-c", script, *args],
            env=env,
            stdout=subprocess.PIPE,
            check=True,
        ).stdout

    return run


MAP_FILE_SCRIPT = """
import ctypes
import sys

import grass.lib.gis as libgis

libgis.G_gisinit("map_file")
path = ctypes.create_string_buffer(libgis.GPATH_MAX)
name, element, file = (arg.encode() for arg in sys.argv[1:])
if file:
    libgis.G_file_name_misc(path, element, file, name, libgis.G_mapset())
else:
    libgis.G_file_name(path, element, name, libgis.G_mapset())
print(path.value.decode())
"""


@pytest.fixture(scope="session")
def map_file():
    """Function which gives the path of a file of a raster map, see map_path"""
    return map_path


def map_path(env, name, element, file=""):
    """Path of a file of a raster map in the current mapset

    The path comes from G_file_name() or, with file, G_file_name_misc(), so
    it follows the layout of the mapset. The file does not need to exist.
    For example, map_path(env, "a", "fcell") for the data of an FCELL map and
    map_path(env, "a", "cell_misc", "null") for its null file.
    """
    return Path(
        subprocess.run(
            [sys.executable, "-c", MAP_FILE_SCRIPT, name, element, file],
            env=env,
            stdout=subprocess.PIPE,
            text=True,
            check=True,
        ).stdout.strip()
    )
