import os

import pytest

import grass.script as gs
from grass.script.task import (
    cmdlist_to_tuple,
    cmdstring_to_tuple,
    cmdtuple_to_list,
    grassTask,
)


@pytest.fixture
def xy_session_patched_env(tmp_path, monkeypatch):
    """Active session in an XY location (scope: function), patching env vars directly.

    This allows functions not accepting an env dictionary argument to work in tests"""
    project = tmp_path / "xy_test"
    gs.create_project(project)
    with gs.setup.init(project, env=os.environ.copy()) as session:
        for key, value in session.env.items():
            monkeypatch.setenv(key, value)
        yield session


def test_mapcalc_simple_e_name(xy_session_patched_env):
    gt = grassTask("r.mapcalc.simple")
    assert gt.get_param("e")["name"] == "e"


def test_mapcalc_simple_expression_name(xy_session_patched_env):
    gt = grassTask("r.mapcalc.simple")
    assert gt.get_param("expression")["name"] == "expression"


def test_d_vect_from_bin(xy_session_patched_env):
    """Tests that a module installed in "$GISBASE/bin can be used with grassTask"""
    task = grassTask("d.vect")
    task.get_param("map")["value"] = "map_name"
    task.get_flag("i")["value"] = True
    task.get_param("layer")["value"] = 1
    task.get_param("label_bcolor")["value"] = "red"
    # the default parameter display is added automatically
    actual = " ".join(task.get_cmd())
    expected = "d.vect -i map=map_name layer=1 display=shape label_bcolor=red"
    assert actual == expected


def test_v_clip_from_scripts(xy_session_patched_env):
    """Tests that a module installed in "$GISBASE/scripts can be used with grassTask"""
    task = grassTask("v.clip")
    task.get_param("input")["value"] = "map_name"
    task.get_flag("r")["value"] = True
    task.get_param("clip")["value"] = "clip_map_name"
    task.get_param("output")["value"] = "output_map_name"
    actual = " ".join(task.get_cmd())
    expected = "v.clip -r input=map_name clip=clip_map_name output=output_map_name"
    assert actual == expected


def test_set_options_grouped_short_flags(xy_session_patched_env):
    """Grouped short flags, long flags, and parameters are applied by set_options."""
    task = grassTask("g.region")
    task.set_options(["-pg", "--quiet", "res=10"])
    assert task.get_flag("p")["value"] is True
    assert task.get_flag("g")["value"] is True
    assert task.get_flag("quiet")["value"] is True
    assert task.get_flag("e")["value"] is False
    assert task.get_param("res")["value"] == "10"


def test_set_options_single_dash_help_flag(xy_session_patched_env):
    """-help sets the help flag rather than individual h/e/l/p flags."""
    task = grassTask("g.region")
    task.set_options(["-help"])
    assert task.get_flag("help")["value"] is True
    assert task.get_flag("e")["value"] is False
    assert task.get_flag("l")["value"] is False
    assert task.get_flag("p")["value"] is False


def test_set_options_grouped_short_flags_with_unlisted_flag(xy_session_patched_env):
    """Unlisted flags in a group are ignored without losing valid ones."""
    task = grassTask("v.db.connect")
    task.set_options(["-po", "map=example"])
    assert task.get_flag("p")["value"] is True
    assert task.get_param("map")["value"] == "example"


def test_cmdlist_to_tuple_grouped_short_flags(xy_session_patched_env):
    """cmdlist_to_tuple and cmdstring_to_tuple handle grouped short flags and -help."""
    assert cmdlist_to_tuple(["g.region", "-pg", "--overwrite", "res=10"]) == (
        "g.region",
        {"flags": "pg", "overwrite": True, "res": "10"},
    )
    assert cmdstring_to_tuple("r.mask -ir") == ("r.mask", {"flags": "ir"})
    assert cmdlist_to_tuple(["g.region", "-p", "-gc"]) == (
        "g.region",
        {"flags": "pgc"},
    )
    assert cmdlist_to_tuple(["g.region", "-help"]) == ("g.region", {"help": True})
    assert cmdtuple_to_list(cmdlist_to_tuple(["g.region", "-help"])) == [
        "g.region",
        "--help",
    ]
    assert "flags" not in cmdlist_to_tuple(["r.in.ascii", "-"])[1]
    assert cmdtuple_to_list(cmdlist_to_tuple(["g.region", "-pg"])) == [
        "g.region",
        "-p",
        "-g",
    ]
