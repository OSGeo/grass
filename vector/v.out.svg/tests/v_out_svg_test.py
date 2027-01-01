# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test v.out.svg attribute export"""

import os

import pytest

import grass.script as gs


@pytest.fixture(scope="module")
def session(tmp_path_factory):
    """Create a project with points that have an attribute table"""
    project = tmp_path_factory.mktemp("v_out_svg") / "test"
    gs.create_project(project)
    with gs.setup.init(project, env=os.environ.copy()) as session:
        gs.run_command("g.region", n=10, s=0, e=10, w=0, res=1, env=session.env)
        gs.run_command(
            "v.random",
            output="points",
            npoints=3,
            seed=1,
            column="height",
            env=session.env,
        )
        yield session


def test_attribute_in_default_layer(session, tmp_path):
    """Attributes are written without setting the layer explicitly"""
    output = tmp_path / "points.svg"
    gs.run_command(
        "v.out.svg",
        input="points",
        output=output,
        type="point",
        attribute="height",
        env=session.env,
    )
    svg = output.read_text()
    assert svg.count("<circle ") == 3
    assert svg.count(' gg:height="') == 3
