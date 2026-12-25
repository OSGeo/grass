# SPDX-FileCopyrightText: 2026 mohammed nizamuddin
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later
"""Tests for psmap MapinfoDialog."""

import os


def test_mapinfo_dialog_none_background(gui_session, wx_app):
    """MapinfoDialog should normalize background=None to 'none' without crashing."""
    from psmap.dialogs import MapinfoDialog
    from psmap.instructions import Instruction, Mapinfo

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
