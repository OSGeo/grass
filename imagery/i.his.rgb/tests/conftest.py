# SPDX-License-Identifier: GPL-2.0-or-later

"""pytest fixtures for i.his.rgb tests"""

import os

import pytest

import grass.script as gs
from grass.experimental import TemporaryMapsetSession
from grass.tools import Tools


@pytest.fixture(scope="module")
def xy_session_for_module(tmp_path_factory):
    """Active session in an XY project with a 10x10 region"""
    project = tmp_path_factory.mktemp("i_his_rgb") / "xy_test"
    gs.create_project(project)
    with (
        gs.setup.init(project, env=os.environ.copy()) as session,
        Tools(session=session) as tools,
    ):
        tools.g_region(s=0, n=10, w=0, e=10, res=1, flags="s")
        yield session


@pytest.fixture
def tools(xy_session_for_module):
    """Tools in a temporary mapset, so each test starts without maps"""
    with (
        TemporaryMapsetSession(env=xy_session_for_module.env) as session,
        Tools(session=session) as tools,
    ):
        yield tools
