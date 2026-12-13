"""Test g.manual"""

import builtins
import importlib.util
from pathlib import Path
from unittest import mock

import pytest


@pytest.fixture
def g_manual():
    builtins.__dict__.setdefault("_", lambda s: s)
    script_path = Path(__file__).resolve().parents[1] / "g.manual.py"
    spec = importlib.util.spec_from_file_location("g_manual_module", script_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.gisbase = "/fake/gisbase"
    module.browser = "xdg-open"
    module.browser_name = "xdg-open"
    module.flags = {"o": True, "i": False, "t": False, "m": False}
    return module


def test_urlopen_response_closed_via_context_manager(g_manual):
    mock_response = mock.MagicMock()
    mock_response.__enter__.return_value = mock_response
    mock_response.getcode.return_value = 200

    with (
        mock.patch.object(g_manual.grass, "version", return_value={"version": "8.5.0"}),
        mock.patch.object(
            g_manual, "urlopen", return_value=mock_response
        ) as mock_urlopen,
        mock.patch.object(g_manual.webbrowser, "open") as mock_browser_open,
    ):
        g_manual.start_browser("r.slope.aspect")

    mock_urlopen.assert_called_once_with(
        "https://grass.osgeo.org/grass85/manuals/r.slope.aspect.html"
    )
    mock_response.__enter__.assert_called_once()
    mock_response.__exit__.assert_called_once()
    mock_browser_open.assert_called_once_with(
        "https://grass.osgeo.org/grass85/manuals/r.slope.aspect.html"
    )


def test_online_addon_fallback_closes_response(g_manual):
    mock_response = mock.MagicMock()
    mock_response.__enter__.return_value = mock_response
    mock_response.getcode.return_value = 404

    with (
        mock.patch.object(g_manual.grass, "version", return_value={"version": "8.5.0"}),
        mock.patch.object(g_manual, "urlopen", return_value=mock_response),
        mock.patch.object(g_manual.webbrowser, "open") as mock_browser_open,
    ):
        g_manual.start_browser("r.custom.addon")

    mock_response.__exit__.assert_called_once()
    mock_browser_open.assert_called_once_with(
        "https://grass.osgeo.org/grass85/manuals/addons/r.custom.addon.html"
    )
