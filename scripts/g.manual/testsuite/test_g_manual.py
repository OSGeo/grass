"""
TEST:      test_g_manual.py

AUTHOR(S): Aaditya Chhipa

PURPOSE:   Test g.manual online manual lookup and response cleanup

SPDX-FileCopyrightText: 2026 Aaditya Chhipa
SPDX-FileCopyrightText: GRASS Development Team
SPDX-License-Identifier: GPL-2.0-or-later
"""

import builtins
import importlib.util
from pathlib import Path
from unittest import mock

from grass.gunittest.case import TestCase
from grass.gunittest.main import test


def _load_g_manual():
    script_path = Path(__file__).resolve().parents[1] / "g.manual.py"
    spec = importlib.util.spec_from_file_location("g_manual_module", script_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestGManualOnlineLookup(TestCase):
    def setUp(self):
        builtins.__dict__.setdefault("_", lambda s: s)
        self.g_manual = _load_g_manual()
        self.g_manual.gisbase = "/fake/gisbase"
        self.g_manual.browser = "xdg-open"
        self.g_manual.browser_name = "xdg-open"
        self.g_manual.flags = {"o": True, "i": False, "t": False, "m": False}

    def test_urlopen_response_closed_via_context_manager(self):
        mock_response = mock.MagicMock()
        mock_response.__enter__.return_value = mock_response
        mock_response.getcode.return_value = 200

        with (
            mock.patch.object(
                self.g_manual.grass, "version", return_value={"version": "8.5.0"}
            ),
            mock.patch.object(
                self.g_manual, "urlopen", return_value=mock_response
            ) as mock_urlopen,
            mock.patch.object(self.g_manual.webbrowser, "open") as mock_browser_open,
        ):
            self.g_manual.start_browser("r.slope.aspect")

        mock_urlopen.assert_called_once_with(
            "https://grass.osgeo.org/grass85/manuals/r.slope.aspect.html"
        )
        mock_response.__enter__.assert_called_once()
        mock_response.__exit__.assert_called_once()
        mock_browser_open.assert_called_once_with(
            "https://grass.osgeo.org/grass85/manuals/r.slope.aspect.html"
        )

    def test_online_addon_fallback_closes_response(self):
        mock_response = mock.MagicMock()
        mock_response.__enter__.return_value = mock_response
        mock_response.getcode.return_value = 404

        with (
            mock.patch.object(
                self.g_manual.grass, "version", return_value={"version": "8.5.0"}
            ),
            mock.patch.object(self.g_manual, "urlopen", return_value=mock_response),
            mock.patch.object(self.g_manual.webbrowser, "open") as mock_browser_open,
        ):
            self.g_manual.start_browser("r.custom.addon")

        mock_response.__exit__.assert_called_once()
        mock_browser_open.assert_called_once_with(
            "https://grass.osgeo.org/grass85/manuals/addons/r.custom.addon.html"
        )


if __name__ == "__main__":
    test()
