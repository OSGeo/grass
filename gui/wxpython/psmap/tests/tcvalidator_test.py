# SPDX-FileCopyrightText: 2026 mohammed nizamuddin
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later
"""Tests for psmap TCValidator."""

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


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("0.500", True),
        ("-1.25", True),
        ("42", True),
        ("abc", False),
        ("1-2", False),
        ("..", False),
        ("1.2.3", False),
        ("-", False),
        ("nan", False),
        ("inf", False),
        ("1e5", False),
    ],
)
def test_tcvalidator_decimal_and_negative_validation(value, expected):
    """TCValidator.Validate should accept digits, '.', and '-' matching OnChar."""
    _ensure_wxpython_gui_on_path()
    wx = pytest.importorskip("wx")
    from psmap.dialogs import TCValidator

    _app = wx.App(False)
    frame = wx.Frame(None)
    try:
        ctrl = wx.TextCtrl(frame, value=value, validator=TCValidator(flag="DIGIT_ONLY"))
        validator = ctrl.GetValidator()
        assert validator.Validate(frame) is expected
    finally:
        frame.Destroy()


def test_tcvalidator_transfer_methods():
    """TCValidator should implement TransferToWindow and TransferFromWindow."""
    _ensure_wxpython_gui_on_path()
    wx = pytest.importorskip("wx")
    from psmap.dialogs import TCValidator

    _app = wx.App(False)
    frame = wx.Frame(None)
    try:
        ctrl = wx.TextCtrl(frame, value="42", validator=TCValidator(flag="DIGIT_ONLY"))
        validator = ctrl.GetValidator()
        assert validator.TransferToWindow() is True
        assert validator.TransferFromWindow() is True
        assert frame.TransferDataToWindow() is True
        assert frame.TransferDataFromWindow() is True
    finally:
        frame.Destroy()


def test_mapinfo_dialog_position_validator():
    """MapinfoDialog position fields should validate and transfer cleanly."""
    _ensure_wxpython_gui_on_path()
    wx = pytest.importorskip("wx")
    from psmap.dialogs import MapinfoDialog
    from psmap.instructions import Instruction, Mapinfo

    _app = wx.App(False)
    parent = wx.Frame(None)
    parent.objectId = []
    try:
        env = os.environ.copy()
        mi = Mapinfo(0, env=env)
        inst = Instruction(0, [], env=env)
        inst.AddInstruction(mi)

        dlg = MapinfoDialog(parent, mi.id, inst, env=env)
        try:
            x_val = dlg.panel.position["xCtrl"].GetValidator()
            y_val = dlg.panel.position["yCtrl"].GetValidator()
            assert x_val.Validate(dlg.panel) is True
            assert y_val.Validate(dlg.panel) is True
            assert x_val.TransferToWindow() is True
            assert x_val.TransferFromWindow() is True
        finally:
            dlg.Destroy()
    finally:
        parent.Destroy()
