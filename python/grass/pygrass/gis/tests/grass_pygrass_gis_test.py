# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test the mapset search path of PyGRASS"""

import os

import pytest

import grass.script as gs
from grass.pygrass import gis


@pytest.fixture
def visible(tmp_path, monkeypatch):
    """Return the search path of a mapset when PERMANENT belongs to another user"""
    project = tmp_path / "test"
    gs.create_project(project)
    with gs.setup.init(project, env=os.environ.copy()) as session:
        gs.run_command("g.mapset", mapset="other", flags="c", env=session.env)
        gs.run_command("g.mapset", mapset="user", flags="c", env=session.env)
    monkeypatch.setattr(
        gis.libgis, "G_mapset_permissions", lambda name: name != b"PERMANENT"
    )
    return gis.VisibleMapset("user", project.name, str(tmp_path))


def test_extend_keeps_mapset_of_another_user(visible):
    """Check that a mapset which is already in the search path stays there"""
    visible.extend(["other"])
    assert visible.read() == ["user", "PERMANENT", "other"]


def test_extend_adds_mapset_of_another_user(visible):
    """Check that a mapset which can only be read can be added"""
    visible.remove("PERMANENT")
    visible.extend(["PERMANENT"])
    assert visible.read() == ["user", "PERMANENT"]
