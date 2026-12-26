"""Test v.in.e00"""

import builtins
import importlib.util
import warnings
from pathlib import Path
from unittest import mock

import pytest


@pytest.fixture
def v_in_e00():
    builtins.__dict__.setdefault("_", lambda s: s)
    script_path = Path(__file__).resolve().parents[1] / "v.in.e00.py"
    spec = importlib.util.spec_from_file_location("v_in_e00_module", script_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_devnull_and_split_files_closed_without_resource_warning(
    v_in_e00, tmp_path, monkeypatch
):
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    e00_file = src_dir / "sample.e00"
    e01_file = src_dir / "sample.e01"
    e00_file.write_bytes(b"part0\n")
    e01_file.write_bytes(b"part1\n")

    work_dir = tmp_path / "work"
    work_dir.mkdir()
    monkeypatch.chdir(work_dir)

    v_in_e00.options = {
        "input": str(e00_file),
        "type": "point",
        "output": "sample_out",
    }

    captured_streams = []

    def fake_call(cmd, stdout=None, stderr=None):
        for stream in (stdout, stderr):
            if stream is not None:
                assert not stream.closed
                captured_streams.append(stream)
        return 0

    with (
        mock.patch.object(v_in_e00.gcore, "find_program", return_value=True),
        mock.patch.object(
            v_in_e00.gcore, "tempfile", return_value=str(work_dir / "tmp_e00")
        ),
        mock.patch.object(v_in_e00.gcore, "call", side_effect=fake_call),
        mock.patch.object(v_in_e00.gcore, "run_command"),
        mock.patch.object(v_in_e00.gvect, "vector_history"),
        warnings.catch_warnings(record=True) as caught,
    ):
        warnings.simplefilter("always", ResourceWarning)
        v_in_e00.main()

    resource_warnings = [w for w in caught if issubclass(w.category, ResourceWarning)]
    assert not resource_warnings
    assert len(captured_streams) == 3
    assert all(stream.closed for stream in captured_streams)
