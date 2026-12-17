"""Fixture for v.generalize tests"""

import os
from types import SimpleNamespace

import pytest

import grass.script as gs


@pytest.fixture(scope="module")
def session(tmp_path_factory):
    """Create a session in a new project"""
    project = tmp_path_factory.mktemp("v_generalize") / "test"
    gs.create_project(project)
    with gs.setup.init(project, env=os.environ.copy()) as grass_session:
        yield SimpleNamespace(env=grass_session.env)
