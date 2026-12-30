"""Tests for gui/wxpython/history/python_export.py"""

import sys
from pathlib import Path

import pytest

from grass.grassdb import history

WXPYTHON_DIR = Path(__file__).resolve().parents[2]
if str(WXPYTHON_DIR) not in sys.path:
    sys.path.insert(0, str(WXPYTHON_DIR))

from history.python_export import (  # noqa: E402
    command_to_python,
    commands_to_python_script,
    export_history_as_python,
    get_api_flavor,
)


@pytest.mark.parametrize(
    ("selection", "expected"),
    [
        (0, "tools"),
        (1, "script"),
        (2, "pygrass"),
        (99, "tools"),
    ],
)
def test_get_api_flavor(selection, expected):
    """Map cmd.pythonAPI selection index to API flavor string."""
    assert get_api_flavor(selection) == expected


@pytest.mark.parametrize(
    ("command", "api_flavor", "expected"),
    [
        (
            "g.region -p raster=elevation",
            "tools",
            'Tools().g_region(flags="p", raster="elevation")',
        ),
        (
            "g.region -p raster=elevation",
            "script",
            'gs.run_command("g.region", flags="p", raster="elevation")',
        ),
        (
            "g.region -p raster=elevation",
            "pygrass",
            'Module("g.region", flags="p", raster="elevation")',
        ),
        ("g.list", "tools", "Tools().g_list()"),
        ("g.list", "script", 'gs.run_command("g.list")'),
        ("g.list", "pygrass", 'Module("g.list")'),
        (
            "v.distance from=pts to=lines",
            "tools",
            'Tools().v_distance(to="lines", **{"from": "pts"})',
        ),
        ("", "tools", ""),
        ("   ", "script", ""),
    ],
)
def test_command_to_python(command, api_flavor, expected):
    """Convert individual GRASS commands into Python calls."""
    assert command_to_python(command, api_flavor=api_flavor) == expected


def test_commands_to_python_script_tools():
    """Generate a runnable Tools API Python script from multiple commands."""
    script = commands_to_python_script(
        ["g.region -p", "", "r.slope.aspect elevation=dem slope=slope"],
        api_flavor="tools",
    )
    assert script == (
        "from grass.tools import Tools\n"
        "\n"
        "tools = Tools()\n"
        "\n"
        'tools.g_region(flags="p")\n'
        'tools.r_slope_aspect(elevation="dem", slope="slope")\n'
    )


def test_commands_to_python_script_script_api():
    """Generate a runnable grass.script Python script."""
    script = commands_to_python_script(
        ["g.region -p", "r.info map=dem"],
        api_flavor="script",
    )
    assert script == (
        "import grass.script as gs\n"
        "\n"
        'gs.run_command("g.region", flags="p")\n'
        'gs.run_command("r.info", map="dem")\n'
    )


def test_commands_to_python_script_pygrass():
    """Generate a runnable PyGRASS Python script."""
    script = commands_to_python_script(
        ["g.region -p"],
        api_flavor="pygrass",
    )
    assert script == (
        'from grass.pygrass.modules import Module\n\nModule("g.region", flags="p")\n'
    )


def test_export_history_as_python(tmp_path):
    """Export entries from a JSON history log into a Python script file."""
    history_path = tmp_path / "history.json"
    history.add_entry(
        history_path,
        {
            "command": "g.region -p",
            "command_info": {"status": "success"},
        },
    )
    history.add_entry(
        history_path,
        {
            "command": "r.info map=elevation",
            "command_info": {"status": "success"},
        },
    )

    target_path = tmp_path / "workflow.py"
    export_history_as_python(history_path, target_path, api_flavor="tools")

    content = target_path.read_text(encoding="utf-8")
    assert content == (
        "from grass.tools import Tools\n"
        "\n"
        "tools = Tools()\n"
        "\n"
        'tools.g_region(flags="p")\n'
        'tools.r_info(map="elevation")\n'
    )
