"""Test where g.manual finds the page to display

The functions under test only check files and URLs, so the online manual
is replaced by a local HTTP server and nothing is opened in a browser.
"""

import functools
import http.server
import importlib.util
import os
import socket
import threading
from pathlib import Path

import pytest

import grass.script as gs
from grass.exceptions import ScriptError


@pytest.fixture(scope="module")
def session(tmp_path_factory):
    """Session mirrored into os.environ, which the messages of the script use

    The mirroring goes through monkeypatch, so the environment is restored
    for the tests which run after this module.
    """
    tmp_path = tmp_path_factory.mktemp("g_manual")
    gs.create_project(tmp_path / "test")
    with (
        pytest.MonkeyPatch.context() as monkeypatch,
        gs.setup.init(tmp_path / "test", env=os.environ.copy()) as session,
    ):
        for key, value in session.env.items():
            if os.environ.get(key) != value:
                monkeypatch.setenv(key, value)
        yield session


class Handler(http.server.SimpleHTTPRequestHandler):
    """Serve the files without logging the requests"""

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def online_manual(tmp_path_factory):
    """URL of a server with a page of a core tool and of an official addon"""
    root = tmp_path_factory.mktemp("online_manual")
    (root / "addons").mkdir()
    (root / "r.core.html").write_text("core tool")
    (root / "addons" / "r.addon.html").write_text("official addon")
    handler = functools.partial(Handler, directory=str(root))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    # The requests must not go to a proxy from the environment of the machine.
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setenv("no_proxy", "127.0.0.1")
        yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


@pytest.fixture
def g_manual(session, online_manual, tmp_path, monkeypatch):
    """The g.manual script imported as a module using a test installation

    The installation has a documentation site with one page and also a page
    in the legacy HTML documentation, which g.manual must not use.
    """
    path = Path(__file__).parents[1] / "g.manual.py"
    spec = importlib.util.spec_from_file_location("g_manual", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    site = tmp_path / "docs" / "mkdocs" / "site"
    site.mkdir(parents=True)
    (site / "r.core.html").write_text("core tool")
    legacy = tmp_path / "docs" / "html"
    legacy.mkdir()
    (legacy / "r.legacy.html").write_text("legacy page")
    module.gisbase = str(tmp_path)
    module.flags = {"o": False}
    module.browser = ""
    module.browser_name = ""
    monkeypatch.setattr(module, "online_manual_url", lambda: online_manual)
    return module


def test_site_page_preferred(g_manual, tmp_path):
    """A page in the local site is used although the page is also online"""
    page = tmp_path / "docs" / "mkdocs" / "site" / "r.core.html"
    assert g_manual.find_html_page("r.core") == page.as_uri()


def test_online_flag_skips_site(g_manual, online_manual):
    """The online page is used with the -o flag although the site has it"""
    g_manual.flags["o"] = True
    assert g_manual.find_html_page("r.core") == f"{online_manual}/r.core.html"


def test_official_addon_online(g_manual, online_manual):
    """An addon is not in the site and its online page is in a subdirectory"""
    page = f"{online_manual}/addons/r.addon.html"
    assert g_manual.find_html_page("r.addon") == page


def test_legacy_html_not_used(g_manual):
    """A page only in the legacy HTML documentation is not found"""
    assert g_manual.find_html_page("r.legacy") is None


def test_unreachable_online_manual(g_manual, monkeypatch):
    """No connection is the same as a missing page and is tried only once"""
    # Nothing listens on a port which was free and is closed again.
    with socket.socket() as closed:
        closed.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{closed.getsockname()[1]}"
    monkeypatch.setattr(g_manual, "online_manual_url", lambda: url)
    requests = []
    urlopen = g_manual.urlopen

    def counting_urlopen(request, **kwargs):
        requests.append(request.full_url)
        return urlopen(request, **kwargs)

    monkeypatch.setattr(g_manual, "urlopen", counting_urlopen)
    assert g_manual.find_html_page("r.addon") is None
    assert requests == [f"{url}/r.addon.html"]


def test_man_page_in_terminal_when_no_html_page(g_manual, monkeypatch):
    """In a terminal, the man page is displayed when no HTML page is found"""
    displayed = []
    monkeypatch.setattr(g_manual, "interactive_terminal", lambda: True)
    monkeypatch.setattr(g_manual, "start_man", displayed.append)
    monkeypatch.setattr(g_manual.webbrowser, "open", displayed.append)
    g_manual.start_browser("r.external")
    assert displayed == ["r.external"]


def test_error_outside_terminal_when_no_html_page(g_manual, monkeypatch):
    """Outside of a terminal, e.g., in the GUI, a missing page is an error"""
    displayed = []
    monkeypatch.setattr(g_manual, "interactive_terminal", lambda: False)
    monkeypatch.setattr(g_manual, "start_man", displayed.append)
    monkeypatch.setattr(g_manual.webbrowser, "open", displayed.append)
    monkeypatch.setattr(gs.core, "raise_on_error", True)
    with pytest.raises(ScriptError, match=r"r\.external"):
        g_manual.start_browser("r.external")
    assert not displayed


def test_browser_opens_found_page(g_manual, monkeypatch, tmp_path):
    """The found page is what the browser opens"""
    opened = []
    monkeypatch.setattr(g_manual.webbrowser, "open", opened.append)
    g_manual.start_browser("r.core")
    page = tmp_path / "docs" / "mkdocs" / "site" / "r.core.html"
    assert opened == [page.as_uri()]
