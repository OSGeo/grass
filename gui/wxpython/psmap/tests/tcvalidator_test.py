# SPDX-FileCopyrightText: 2026 mohammed nizamuddin
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later
"""Tests for psmap TCValidator."""

import os

import pytest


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
def test_tcvalidator_decimal_and_negative_validation(
    gui_session, wx_app, value, expected
):
    """TCValidator.Validate should accept digits, '.', and '-' matching OnChar."""
    wx = pytest.importorskip("wx")
    from psmap.dialogs import TCValidator

    frame = wx.Frame(None)
    try:
        ctrl = wx.TextCtrl(frame, value=value, validator=TCValidator(flag="DIGIT_ONLY"))
        validator = ctrl.GetValidator()
        assert validator.Validate(frame) is expected
    finally:
        frame.Destroy()


def test_tcvalidator_transfer_methods(gui_session, wx_app):
    """TCValidator should implement TransferToWindow and TransferFromWindow."""
    wx = pytest.importorskip("wx")
    from psmap.dialogs import TCValidator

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


def test_mapinfo_dialog_position_validator(gui_session, wx_app):
    """MapinfoDialog position fields should validate and transfer cleanly."""
    wx = pytest.importorskip("wx")
    from psmap.dialogs import MapinfoDialog
    from psmap.instructions import Instruction, Mapinfo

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
