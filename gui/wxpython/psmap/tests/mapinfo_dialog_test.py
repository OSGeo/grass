# SPDX-FileCopyrightText: 2026 mohammed nizamuddin
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later
"""Tests for psmap MapinfoDialog."""

import os
import sys
from pathlib import Path

import pytest


def _ensure_wxpython_gui_on_path():
    gisbase = os.environ.get("GISBASE")
    if gisbase:
        wxpython_dir = str(Path(gisbase) / "gui" / "wxpython")
        if wxpython_dir not in sys.path:
            sys.path.insert(0, wxpython_dir)


def test_mapinfo_dialog_none_background(tmp_path):
    """MapinfoDialog should normalize background=None to 'none' without crashing."""
    _ensure_wxpython_gui_on_path()
    wx = pytest.importorskip("wx")
    from psmap.dialogs import MapinfoDialog
    from psmap.instructions import Instruction, Mapinfo

    _app = wx.App(False)
    env = os.environ.copy()
    mi = Mapinfo(0, env=env)
    mi.SetInstruction(
        {
            "background": None,
            "border": None,
            "color": "black",
            "font": "Helvetica",
            "fontsize": 10,
            "where": (1, 1),
            "unit": "inch",
        }
    )
    inst = Instruction(0, [], env=env)
    inst.AddInstruction(mi)

    dlg = MapinfoDialog(None, mi.id, inst, env=env)
    try:
        assert dlg.mapinfoDict["background"] == "none"
        assert dlg.mapinfoDict["border"] == "none"
        assert dlg.colors["backgroundCtrl"].GetValue() is False
        assert dlg.colors["borderCtrl"].GetValue() is False
    finally:
        dlg.Destroy()
