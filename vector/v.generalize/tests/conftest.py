"""Fixtures for v.generalize tests"""

import os

import pytest

import grass.script as gs
from grass.tools import Tools


@pytest.fixture(scope="module")
def session(tmp_path_factory):
    """Create a session in a new project"""
    project = tmp_path_factory.mktemp("v_generalize") / "test"
    gs.create_project(project)
    with gs.setup.init(project, env=os.environ.copy()) as grass_session:
        yield grass_session


@pytest.fixture
def tools(session):
    """Tools in the session which overwrite outputs and capture stderr"""
    return Tools(session=session, overwrite=True, consistent_return_value=True)
