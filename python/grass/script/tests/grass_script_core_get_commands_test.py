"""Test grass.script.core.get_commands function"""

import os
import sys

import pytest

import grass.script as gs


def common_test_code(executables_set, scripts_dict):
    """Assert results

    Assuming we should always have some executables on path for this to pass a test.
    """
    assert len(executables_set)
    assert "g.region" in executables_set
    if sys.platform == "win32":
        assert len(scripts_dict.items())
        # Just in case this is not a standard dictionary object.
        assert len(scripts_dict.keys()) == len(scripts_dict.items())
        assert "r.shade" in scripts_dict[".py"]
    else:
        assert "r.shade" in executables_set


def test_no_explicit_session():
    """Test without explicit session setup here"""
    executables_set, scripts_dict = gs.get_commands()
    common_test_code(executables_set, scripts_dict)


@pytest.mark.usefixtures("mock_no_session")
def test_no_session_mocked():
    """Test with mocked no session"""
    executables_set, scripts_dict = gs.get_commands()
    common_test_code(executables_set, scripts_dict)


@pytest.mark.usefixtures("mock_no_session")
def test_env_not_modified():
    """Check that no environment is modified"""
    original = os.environ.copy()
    env = os.environ.copy()
    executables_set, scripts_dict = gs.get_commands(env=env)
    common_test_code(executables_set, scripts_dict)
    session_variables = ["GISRC", "GISBASE", "PATH"]
    for variable in session_variables:
        if variable in original:
            # The provided environment was not modified.
            assert original[variable] == env[variable]
            # The global environment was not modified.
            assert original[variable] == os.environ[variable]
        else:
            assert variable not in env
            assert variable not in os.environ


@pytest.mark.usefixtures("mock_no_session")
def test_in_session(tmp_path):
    """Test with mocked no session"""
    # TODO: Use env=os.environ.copy()
    project = tmp_path / "project"
    gs.create_project(project)
    with gs.setup.init(project, env=os.environ.copy()) as session:
        executables_set, scripts_dict = gs.get_commands(env=session.env)
    common_test_code(executables_set, scripts_dict)


def test_only_tools_listed_on_windows(tmp_path, monkeypatch):
    """Check that files which are not tools are left out on Windows"""
    for file_name in [
        "bin/g.region.exe",
        "bin/g.region.exe.manifest",
        "bin/r.shade.bat",
        "bin/R.bat",
        "bin/clip2r.js",
        "bin/libintl-8.dll",
        "bin/README",
        "scripts/r.shade.py",
        "scripts/r.shade.bat",
    ]:
        path = tmp_path / file_name
        path.parent.mkdir(exist_ok=True)
        path.touch()
    monkeypatch.setattr(sys, "platform", "win32")
    executables_set, scripts_dict = gs.get_commands(env={"GISBASE": str(tmp_path)})
    assert executables_set == {"g.region", "r.shade"}
    assert scripts_dict == {".py": ["r.shade"]}


def test_addon_base_on_windows(tmp_path, monkeypatch):
    """Check that bin and scripts in GRASS_ADDON_BASE are listed on Windows"""
    gisbase = tmp_path / "gisbase"
    addon_base = tmp_path / "addons"
    for root, file_names in [
        (gisbase, ["bin/g.region.exe", "scripts/r.shade.py"]),
        (
            addon_base,
            [
                "bin/r.stream.distance.exe",
                "bin/r.stream.distance.exe.manifest",
                "bin/r.lake.series.bat",
                "scripts/r.lake.series.py",
                "scripts/r.lake.series.bat",
            ],
        ),
    ]:
        for file_name in file_names:
            path = root / file_name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
    (addon_base / "scripts" / "subdir.py").mkdir()
    monkeypatch.setattr(sys, "platform", "win32")
    executables_set, scripts_dict = gs.get_commands(
        env={"GISBASE": str(gisbase), "GRASS_ADDON_BASE": str(addon_base)}
    )
    assert executables_set == {
        "g.region",
        "r.shade",
        "r.stream.distance",
        "r.lake.series",
    }
    assert scripts_dict == {".py": ["r.shade", "r.lake.series"]}


def test_addon_base(tmp_path, monkeypatch):
    """Check that bin and scripts in GRASS_ADDON_BASE are listed on non-Windows"""
    gisbase = tmp_path / "gisbase"
    addon_base = tmp_path / "addons"
    for root, file_names in [
        (gisbase, ["bin/g.region"]),
        (addon_base, ["bin/r.stream.distance", "scripts/r.lake.series"]),
    ]:
        for file_name in file_names:
            path = root / file_name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
    (addon_base / "scripts" / "__pycache__").mkdir()
    monkeypatch.setattr(sys, "platform", "linux")
    executables_set, scripts_dict = gs.get_commands(
        env={"GISBASE": str(gisbase), "GRASS_ADDON_BASE": str(addon_base)}
    )
    assert executables_set == {"g.region", "r.stream.distance", "r.lake.series"}
    assert scripts_dict == {}


def test_addon_path_multiple_dirs(tmp_path, monkeypatch):
    """Check that get_commands scans multiple directories in GRASS_ADDON_PATH"""
    gisbase = tmp_path / "gisbase"
    (gisbase / "bin").mkdir(parents=True)
    (gisbase / "bin" / "g.region").touch()

    addon_a = tmp_path / "addon_a"
    addon_a.mkdir()
    (addon_a / "my_custom_cmd_a").touch()
    (addon_a / "docs").mkdir()

    addon_b = tmp_path / "addon_b"
    addon_b.mkdir()
    (addon_b / "my_custom_cmd_b").touch()

    not_a_dir = tmp_path / "not_a_dir"
    not_a_dir.touch()
    missing_dir = tmp_path / "missing_dir"

    addon_path = os.pathsep.join(
        ["", str(addon_a), "", str(addon_b), str(not_a_dir), str(missing_dir), ""]
    )
    monkeypatch.setattr(sys, "platform", "linux")
    executables_set, scripts_dict = gs.get_commands(
        env={
            "GISBASE": str(gisbase),
            "GRASS_ADDON_BASE": str(tmp_path / "missing_addon_base"),
            "GRASS_ADDON_PATH": addon_path,
        }
    )
    assert executables_set == {"g.region", "my_custom_cmd_a", "my_custom_cmd_b"}
    assert scripts_dict == {}


def test_addon_path_on_windows(tmp_path, monkeypatch):
    """Check GRASS_ADDON_PATH filtering, non-dir handling, and deduplication on Windows"""
    gisbase = tmp_path / "gisbase"
    for file_name in ["bin/g.region.exe", "scripts/r.shade.py"]:
        path = gisbase / file_name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()

    addon_a = tmp_path / "addon_a"
    addon_a.mkdir()
    for file_name in ["my_custom_cmd_a.py", "my_custom_cmd_a.bat", "r.shade.py"]:
        (addon_a / file_name).touch()
    (addon_a / "subdir.py").mkdir()

    addon_b = tmp_path / "addon_b"
    addon_b.mkdir()
    for file_name in [
        "my_custom_cmd_b.exe",
        "my_custom_cmd_c.EXE",
        "my_custom_cmd_d.PY",
        "my_custom_cmd_b.exe.manifest",
        "README",
    ]:
        (addon_b / file_name).touch()

    not_a_dir = tmp_path / "not_a_dir.py"
    not_a_dir.touch()

    addon_path = os.pathsep.join(["", str(addon_a), str(addon_b), str(not_a_dir), ""])
    monkeypatch.setattr(sys, "platform", "win32")
    executables_set, scripts_dict = gs.get_commands(
        env={"GISBASE": str(gisbase), "GRASS_ADDON_PATH": addon_path}
    )
    assert executables_set == {
        "g.region",
        "r.shade",
        "my_custom_cmd_a",
        "my_custom_cmd_b",
        "my_custom_cmd_c",
        "my_custom_cmd_d",
    }
    assert scripts_dict == {".py": ["r.shade", "my_custom_cmd_a", "my_custom_cmd_d"]}
