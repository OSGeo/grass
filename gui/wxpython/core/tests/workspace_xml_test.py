# SPDX-FileCopyrightText: 2026 mohammed nizamuddin
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later
"""Tests for XML escaping in core.workspace.WriteWorkspaceFile."""

import io
import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

import pytest


def _ensure_wxpython_gui_on_path():
    gisbase = os.environ.get("GISBASE")
    if gisbase:
        wxpython_dir = str(Path(gisbase) / "gui" / "wxpython")
        if wxpython_dir not in sys.path:
            sys.path.insert(0, wxpython_dir)


def test_filter_value_no_double_escaping():
    """__filterValue should escape '&' first, plus '<', '>', and '\"'."""
    _ensure_wxpython_gui_on_path()
    pytest.importorskip("wx")
    from core.workspace import WriteWorkspaceFile

    writer = WriteWorkspaceFile.__new__(WriteWorkspaceFile)
    assert writer._WriteWorkspaceFile__filterValue("elev < 100") == "elev &lt; 100"
    assert (
        writer._WriteWorkspaceFile__filterValue('a > b & "c"')
        == "a &gt; b &amp; &quot;c&quot;"
    )


def test_write_workspace_escapes_session_and_cwd(monkeypatch):
    """WriteWorkspaceFile should XML-escape database, location, mapset, and cwd."""
    _ensure_wxpython_gui_on_path()
    pytest.importorskip("wx")
    import core.workspace as workspace_mod

    monkeypatch.setattr(
        workspace_mod,
        "get_database_location_mapset",
        lambda: ("/tmp/R&D/grassdata", "loc<1>", "map&set"),
    )
    monkeypatch.setattr(
        workspace_mod.UserSettings,
        "Get",
        lambda *args, **kwargs: False,
    )

    lmgr = SimpleNamespace(
        GetPosition=lambda: (0, 0),
        GetSize=lambda: (800, 600),
        GetCwdPath=lambda: "/tmp/work & test",
        GetLayerNotebook=lambda: SimpleNamespace(GetPageCount=lambda: 0),
    )

    out = io.BytesIO()
    workspace_mod.WriteWorkspaceFile(lmgr, out)
    xml_text = out.getvalue().decode("utf-8")

    root = ET.fromstring(xml_text)
    session = root.find("session")
    assert session is not None
    assert session.find("database").text == "/tmp/R&D/grassdata"
    assert session.find("location").text == "loc<1>"
    assert session.find("mapset").text == "map&set"
    assert root.find("layer_manager/cwd").text == "/tmp/work & test"


def test_write_workspace_escapes_display_group_layer_and_command_names(monkeypatch):
    """Display, group, layer, and command names with &, <, >, \" should parse cleanly."""
    _ensure_wxpython_gui_on_path()
    pytest.importorskip("wx")
    import core.workspace as workspace_mod

    monkeypatch.setattr(
        workspace_mod,
        "get_database_location_mapset",
        lambda: ("/tmp/grassdata", "loc", "mapset"),
    )
    monkeypatch.setattr(
        workspace_mod.UserSettings,
        "Get",
        lambda *args, **kwargs: False,
    )
    monkeypatch.setattr(
        workspace_mod.gcore,
        "region",
        lambda **kwargs: {"b": 0.0, "t": 1.0, "tbres": 1.0},
    )

    class FakeItem:
        def __init__(self, item_id, text, layer_type, cmd=None, children=None):
            self.item_id = item_id
            self.text = text
            self.layer_type = layer_type
            self.cmd = cmd
            self.children = children or []
            self.next_sibling = None

        def IsOk(self):
            return True

        def IsChecked(self):
            return True

    cmd_text = 'd.vect map=roads where="name=\'A&B\' AND id<5"'
    raster_item = FakeItem(
        "rast1",
        'dem "R&D" <1>',
        "raster",
        cmd=["d.rast", {"map": "dem"}],
    )
    cmd_item = FakeItem("cmd1", cmd_text, "command", cmd=cmd_text)
    raster_item.next_sibling = cmd_item
    group_item = FakeItem("grp1", 'Group "A&B"', "group", children=[raster_item])

    class FakeMapTree:
        root = "root"

        def GetRootItem(self):
            return "root"

        def GetFirstChild(self, parent):
            if parent == "root":
                return (group_item, None)
            return (parent.children[0], None)

        def GetNextSibling(self, item):
            return item.next_sibling

        def GetSelections(self):
            return []

        def GetItemText(self, item):
            return item.text

        def GetLayerInfo(self, item, key):
            if key == "type":
                return item.layer_type
            if key == "maplayer":
                return SimpleNamespace(
                    GetCmd=lambda string=False: item.cmd,
                    GetOpacity=lambda: 1.0,
                )
            if key == "vdigit":
                return None
            if key == "nviz":
                return None
            return None

        def GetMap(self):
            return SimpleNamespace(
                GetCurrentRegion=lambda: {"w": 0.0, "s": 0.0, "e": 1.0, "n": 1.0}
            )

        def GetMapDisplay(self):
            return SimpleNamespace(
                IsDocked=lambda: True,
                GetPosition=lambda: (0, 0),
                GetSize=lambda: (640, 480),
                toolbars={
                    "map": SimpleNamespace(
                        combo=SimpleNamespace(GetSelection=lambda: 0)
                    )
                },
                mapWindowProperties=SimpleNamespace(
                    autoRender=False,
                    showRegion=False,
                    alignExtent=False,
                    resolution=False,
                ),
                statusbarManager=SimpleNamespace(GetMode=lambda: 0),
                IsStatusbarShown=lambda: True,
                GetMapToolbar=lambda: SimpleNamespace(IsShown=lambda: True),
                GetProperty=lambda name: False,
                GetMap=lambda: SimpleNamespace(GetListOfOverlays=list),
                GetMapWindow=lambda: SimpleNamespace(GetClientSize=lambda: (640, 480)),
                decorations={},
                MapWindow3D=None,
            )

    fake_tree = FakeMapTree()
    lmgr = SimpleNamespace(
        GetPosition=lambda: (0, 0),
        GetSize=lambda: (800, 600),
        GetCwdPath=lambda: "",
        GetLayerNotebook=lambda: SimpleNamespace(
            GetPageCount=lambda: 1,
            GetPageText=lambda page: 'Display "R&D" <1>',
            GetPage=lambda page: SimpleNamespace(maptree=fake_tree),
        ),
    )

    out = io.BytesIO()
    workspace_mod.WriteWorkspaceFile(lmgr, out)
    xml_text = out.getvalue().decode("utf-8")

    root = ET.fromstring(xml_text)
    display = root.find("display")
    assert display is not None
    assert display.attrib["name"] == 'Display "R&D" <1>'

    group = display.find("group")
    assert group is not None
    assert group.attrib["name"] == 'Group "A&B"'

    layers = group.findall("layer")
    assert len(layers) == 2
    assert layers[0].attrib["name"] == 'dem "R&D" <1>'
    assert layers[1].attrib["type"] == "command"
    assert layers[1].attrib["name"] == cmd_text


def test_write_workspace_escapes_overlay_params(monkeypatch):
    """Overlay parameter values with &, <, >, \" should be escaped and parse cleanly."""
    _ensure_wxpython_gui_on_path()
    pytest.importorskip("wx")
    import core.workspace as workspace_mod

    monkeypatch.setattr(
        workspace_mod,
        "get_database_location_mapset",
        lambda: ("/tmp/grassdata", "loc", "mapset"),
    )
    monkeypatch.setattr(
        workspace_mod.UserSettings,
        "Get",
        lambda *args, **kwargs: False,
    )
    monkeypatch.setattr(
        workspace_mod.gcore,
        "region",
        lambda **kwargs: {"b": 0.0, "t": 1.0, "tbres": 1.0},
    )

    class FakeMapTree:
        root = "root"

        def GetFirstChild(self, parent):
            return (SimpleNamespace(IsOk=lambda: False), None)

        def GetSelections(self):
            return []

        def GetMap(self):
            return SimpleNamespace(
                GetCurrentRegion=lambda: {"w": 0.0, "s": 0.0, "e": 1.0, "n": 1.0}
            )

        def GetMapDisplay(self):
            return SimpleNamespace(
                IsDocked=lambda: True,
                GetPosition=lambda: (0, 0),
                GetSize=lambda: (640, 480),
                toolbars={
                    "map": SimpleNamespace(
                        combo=SimpleNamespace(GetSelection=lambda: 0)
                    )
                },
                mapWindowProperties=SimpleNamespace(
                    autoRender=False,
                    showRegion=False,
                    alignExtent=False,
                    resolution=False,
                ),
                statusbarManager=SimpleNamespace(GetMode=lambda: 0),
                IsStatusbarShown=lambda: True,
                GetMapToolbar=lambda: SimpleNamespace(IsShown=lambda: True),
                GetProperty=lambda name: False,
                GetMapWindow=lambda: SimpleNamespace(GetClientSize=lambda: (640, 480)),
                decorations={
                    1: SimpleNamespace(
                        cmd=["d.text", 'text=R&D <1> "A"', "at=10,20"],
                        coords=(64, 96),
                    )
                },
                MapWindow3D=None,
            )

    fake_tree = FakeMapTree()
    lmgr = SimpleNamespace(
        GetPosition=lambda: (0, 0),
        GetSize=lambda: (800, 600),
        GetCwdPath=lambda: "",
        GetLayerNotebook=lambda: SimpleNamespace(
            GetPageCount=lambda: 1,
            GetPageText=lambda page: "Display 1",
            GetPage=lambda page: SimpleNamespace(maptree=fake_tree),
        ),
    )

    out = io.BytesIO()
    workspace_mod.WriteWorkspaceFile(lmgr, out)
    xml_text = out.getvalue().decode("utf-8")

    root = ET.fromstring(xml_text)
    overlay = root.find("display/overlay[@name='d.text']")
    assert overlay is not None
    param = overlay.find("parameter[@name='text']/value")
    assert param is not None
    assert param.text == 'R&D <1> "A"'
