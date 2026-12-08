"""Test finding the precompiled addons for MS-Windows on an alternative server

The function under test only builds and checks URLs, so the test runs on
every platform against a local HTTP server.
"""

import functools
import http.server
import importlib.util
import os
import threading
from pathlib import Path

import pytest

import grass.script as gs
from grass.exceptions import ScriptError

VERSION = "8.6.0dev"
PLATFORM = "osgeo4w-x86_64"

# Base directory on the server and the directory with the files under it
# for each supported layout.
LAYOUTS = {
    "platform": f"platform/{PLATFORM}/{VERSION}",
    "version": f"version/{VERSION}",
    "files": "files",
}


@pytest.fixture(scope="module")
def session(tmp_path_factory):
    """Session mirrored into os.environ, which the messages of the script use

    The mirroring goes through monkeypatch, so the environment is restored
    for the tests which run after this module.
    """
    tmp_path = tmp_path_factory.mktemp("g_extension_addon_server")
    gs.create_project(tmp_path / "test")
    with (
        pytest.MonkeyPatch.context() as monkeypatch,
        gs.setup.init(tmp_path / "test", env=os.environ.copy()) as session,
    ):
        for key, value in session.env.items():
            if os.environ.get(key) != value:
                monkeypatch.setenv(key, value)
        yield session


@pytest.fixture(scope="module")
def g_extension(session):
    """The g.extension script imported as a module for a GRASS 8.6 dev build"""
    path = Path(__file__).parents[1] / "g.extension.py"
    spec = importlib.util.spec_from_file_location("g_extension", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.VERSION = VERSION.split(".")
    module.BUILD_PLATFORM = "x86_64-w64-mingw32"
    return module


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    """URL of a local server with the three supported layouts"""
    root = tmp_path_factory.mktemp("addon_server")
    for directory in LAYOUTS.values():
        (root / directory).mkdir(parents=True)
        (root / directory / "modules.xml").write_text("<addons/>")
        (root / directory / "r.tpi.zip").write_bytes(b"")
    handler = functools.partial(
        http.server.SimpleHTTPRequestHandler, directory=str(root)
    )
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


@pytest.mark.parametrize(("base", "directory"), LAYOUTS.items())
@pytest.mark.parametrize("file_name", ["r.tpi.zip", "modules.xml"])
def test_layouts(g_extension, server, monkeypatch, base, directory, file_name):
    """Each layout is found with and without a trailing slash in the base"""
    for suffix in ["", "/"]:
        monkeypatch.setenv("GRASS_ADDONS_BASE_URL", f"{server}/{base}{suffix}")
        found = g_extension.windows_addons_directory(file_name)
        assert found == f"{server}/{directory}"


def test_missing_file(g_extension, server, monkeypatch):
    """A file in none of the layouts ends with an error naming the URLs tried"""
    monkeypatch.setenv("GRASS_ADDONS_BASE_URL", f"{server}/version")
    previous = gs.set_raise_on_error(True)
    try:
        with pytest.raises(ScriptError) as error:
            g_extension.windows_addons_directory("r.missing.zip")
    finally:
        gs.set_raise_on_error(previous)
    for directory in [f"{PLATFORM}/{VERSION}", VERSION, ""]:
        url = f"{server}/version/{directory}".rstrip("/") + "/r.missing.zip"
        assert f"{url} (HTTP Error 404" in str(error.value)


def test_base_url_without_scheme(g_extension, monkeypatch):
    """A base URL without http:// or https:// is reported, not probed"""
    monkeypatch.setenv("GRASS_ADDONS_BASE_URL", "addons.example.org/addons")
    previous = gs.set_raise_on_error(True)
    try:
        with pytest.raises(ScriptError, match="https://"):
            g_extension.windows_addons_directory("r.tpi.zip")
    finally:
        gs.set_raise_on_error(previous)


def test_default_server(g_extension, monkeypatch):
    """Without a setting, the project server directory is used without a request"""
    monkeypatch.delenv("GRASS_ADDONS_BASE_URL", raising=False)
    monkeypatch.setattr(gs, "gisenv", lambda *args, **kwargs: {})
    assert (
        g_extension.windows_addons_directory("r.tpi.zip")
        == f"https://grass.osgeo.org/addons/grass8/binaries/{PLATFORM}/{VERSION}"
    )
