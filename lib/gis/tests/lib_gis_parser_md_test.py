# SPDX-FileCopyrightText: 2026 Vaclav Petras
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of --md-description CLI"""

import pytest

TABS = [
    '=== "Command line"',
    '=== "Python (grass.tools)"',
    '=== "Python (grass.script)"',
]


@pytest.fixture(scope="module")
def r_univar_md(tools):
    """Markdown description of a tool with options, flags, and a format option"""
    return tools.call_cmd(["r.univar", "--md-description"]).text


def test_front_matter(r_univar_md):
    """Check the front matter and the page title"""
    lines = r_univar_md.splitlines()
    assert lines[0] == "---"
    end = lines.index("---", 1)
    keys = [line.split(":", maxsplit=1)[0] for line in lines[1:end]]
    assert keys[:3] == ["name", "description", "keywords"]
    assert lines[1] == "name: r.univar"
    assert lines[end + 2] == "# r.univar"


def test_interface_tabs(r_univar_md):
    """Check that each interface has a tab in the usage and in the parameters"""
    usage, parameters = r_univar_md.split("\n## Parameters\n")
    for part in (usage, parameters):
        positions = [part.index(tab) for tab in TABS]
        assert positions == sorted(positions)
        assert all(part.count(tab) == 1 for tab in TABS)


@pytest.mark.parametrize(
    ("tool", "join"),
    [
        # Label without a period at the end
        ("g.copy", "elements. Copies"),
        # Label with a period at the end
        ("r.univar", "raster map. Statistics"),
    ],
)
def test_description_from_label_and_description(tools, tool, join):
    """Check that label and description are joined as two sentences"""
    text = tools.call_cmd([tool, "--md-description"]).text
    line = text.splitlines()[2]
    assert line.startswith('description: "')
    assert join in line
    assert ".." not in line
