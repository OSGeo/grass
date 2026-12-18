import json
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
        # Save as default, so that the temporary mapsets get this region too.
        tools.g_region(n=20, s=0, e=20, w=0, rows=20, cols=20, flags="s")
        tools.r_mapcalc(expression="data = row() + col()")
        tools.r_mapcalc(expression="raster_mask = if(row() < 10, 1, null())")
        yield session


@pytest.fixture
def session(session_for_module):
    """A session in a temporary mapset with the region of session_for_module"""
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


MAP_FILES_SCRIPT = """
import ctypes
import json
import sys

import grass.lib.gis as libgis

libgis.G_gisinit("map_files")
path = ctypes.create_string_buffer(libgis.GPATH_MAX)
for name, element, file in json.loads(sys.argv[1]):
    name, element, file = name.encode(), element.encode(), file.encode()
    if file:
        libgis.G_file_name_misc(path, element, file, name, libgis.G_mapset())
    else:
        libgis.G_file_name(path, element, name, libgis.G_mapset())
    print(path.value.decode())
"""


@pytest.fixture(scope="session")
def map_files(run_library_script):
    """Function which gives the paths of files of raster maps in the current mapset

    The function takes the environment of a session and a list of (name,
    element, file) triples, and returns a list of paths. The paths come from
    G_file_name() or, with a non-empty file, G_file_name_misc(), so they
    follow the layout of the mapset. The files do not need to exist. For
    example, ("a", "fcell", "") is the data of an FCELL map and
    ("a", "cell_misc", "null") its null file. All paths are looked up in one
    process.
    """

    def map_paths(env, files):
        output = run_library_script(env, MAP_FILES_SCRIPT, json.dumps(files))
        return [Path(line) for line in output.decode().splitlines()]

    return map_paths
