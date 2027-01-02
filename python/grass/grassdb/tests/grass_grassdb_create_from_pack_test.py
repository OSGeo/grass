import io
import os
import tarfile
from pathlib import Path

import pytest

import grass.script as gs
from grass.tools import Tools
from grass.grassdb.create import create_project_from_pack, set_project_crs_from_pack


@pytest.mark.parametrize("project_path_type", [str, Path])
@pytest.mark.parametrize("file_path_type", [str, Path])
def test_path_types(
    tmp_path, project_path_type, file_path_type, pack_raster_file4x5_rows
):
    """Check that different path types are supported"""
    path = tmp_path / "project"
    create_project_from_pack(
        project_path_type(path), file_path_type(pack_raster_file4x5_rows)
    )
    path.exists()
    with (
        gs.setup.init(path, env=os.environ.copy()) as session,
        Tools(session=session) as tools,
    ):
        result_dict = tools.g_proj(flags="p", format="projjson")
        assert result_dict["id"]["authority"] == "EPSG"
        assert result_dict["id"]["code"] == 3358


def test_set_crs_in_xy(tmp_path, pack_raster_file4x5_rows):
    """Check that set CRS replaces the original CRS (and region)"""
    project = tmp_path / "project"
    gs.create_project(project, epsg=4326)
    project.exists()
    with (
        gs.setup.init(project, env=os.environ.copy()) as session,
        Tools(session=session) as tools,
    ):
        region = tools.g_region(rows=42, cols=50, flags="p", format="json")
        assert region["crs"]["type"] == "ll"
        assert region["rows"] == 42
        assert region["cols"] == 50
    set_project_crs_from_pack(project, pack_raster_file4x5_rows)
    with (
        gs.setup.init(project, env=os.environ.copy()) as session,
        Tools(session=session) as tools,
    ):
        result_dict = tools.g_proj(flags="p", format="projjson")
        assert result_dict["id"]["authority"] == "EPSG"
        assert result_dict["id"]["code"] == 3358
        region = tools.g_region(flags="p", format="json")
        assert region["crs"]["type"] == "other"
        assert region["crs"]["type_code"] == 99
        assert region["crs"]["zone"] is None
        assert region["rows"] == 1
        assert region["cols"] == 1


def test_create_project_from_pack_cleanup_on_broken_pack(tmp_path):
    """Check that failed pack creation removes any partial project directory."""
    project = tmp_path / "project"
    broken_pack = tmp_path / "broken.rpack"
    broken_pack.write_bytes(b"not a raster pack")

    with pytest.raises(tarfile.ReadError):
        create_project_from_pack(project, broken_pack)

    assert not project.exists()


def test_create_project_from_pack_cleanup_on_missing_file(tmp_path):
    """Check that missing pack file removes any partial project directory."""
    project = tmp_path / "project"

    with pytest.raises(FileNotFoundError):
        create_project_from_pack(project, tmp_path / "missing.rpack")

    assert not project.exists()


@pytest.mark.parametrize("with_member", [False, True])
def test_create_project_from_pack_cleanup_on_incomplete_pack(tmp_path, with_member):
    """Check that incomplete or empty tar pack cleans up partial directory."""
    project = tmp_path / "project"
    incomplete_pack = tmp_path / "incomplete.rpack"
    with tarfile.open(incomplete_pack, "w:gz") as tar:
        if with_member:
            dir_info = tarfile.TarInfo("raster_name")
            dir_info.type = tarfile.DIRTYPE
            tar.addfile(dir_info)
            file_info = tarfile.TarInfo("raster_name/cell")
            payload = b"data"
            file_info.size = len(payload)
            tar.addfile(file_info, io.BytesIO(payload))

    with pytest.raises(ValueError, match="Missing complete CRS info"):
        create_project_from_pack(project, incomplete_pack)

    assert not project.exists()


def test_create_project_from_pack_preserves_existing_directory(tmp_path):
    """Check that direct call does not delete an already existing directory."""
    project = tmp_path / "project"
    project.mkdir()
    marker = project / "keep.txt"
    marker.write_text("existing data", encoding="utf-8")

    broken_pack = tmp_path / "broken.rpack"
    broken_pack.write_bytes(b"not a raster pack")

    with pytest.raises(FileExistsError):
        create_project_from_pack(project, broken_pack)

    assert marker.read_text(encoding="utf-8") == "existing data"
