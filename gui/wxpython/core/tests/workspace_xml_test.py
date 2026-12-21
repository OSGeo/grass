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
    """__filterValue should escape '&' before '<' and '>' without double-escaping."""
    _ensure_wxpython_gui_on_path()
    pytest.importorskip("wx")
    from core.workspace import WriteWorkspaceFile

    writer = WriteWorkspaceFile.__new__(WriteWorkspaceFile)
    assert writer._WriteWorkspaceFile__filterValue("elev < 100") == "elev &lt; 100"
    assert (
        writer._WriteWorkspaceFile__filterValue("a > b & c") == "a &gt; b &amp; c"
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
