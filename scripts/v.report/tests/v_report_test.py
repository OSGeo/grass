"""Tests for v.report resource cleanup and pipe handling."""

import gc
import importlib.util
import io
import subprocess
import sys
import warnings
from pathlib import Path
from unittest.mock import patch

import pytest


class _FakePipe:
    """Minimal context-managed pipe stub tracking close/exit state."""

    def __init__(self, lines, returncode=0):
        data = b"\n".join(lines) + b"\n" if lines else b""
        self.stdout = io.BytesIO(data)
        self.returncode = returncode
        self.exited = False
        self.waited = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.stdout.close()
        self.waited = True
        self.exited = True

    def wait(self):
        self.waited = True
        return self.returncode


def _load_v_report():
    """Load scripts/v.report/v.report.py without importing it as a package."""
    script_path = Path(__file__).resolve().parents[1] / "v.report.py"
    spec = importlib.util.spec_from_file_location("v_report", script_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module._ = lambda text: text
    module.options = {
        "map": "test_vec",
        "layer": "1",
        "option": "area",
        "units": "",
        "sort": "",
        "separator": "pipe",
    }
    module.flags = {"c": False, "d": False}
    return module


def test_main_with_table_closes_pipes_and_uses_devnull(capsys):
    """Table mode closes both pipes via context managers and passes DEVNULL."""
    mod = _load_v_report()
    pipes = [
        _FakePipe([b"cat|label", b"1|one"]),
        _FakePipe([b"cat|area", b"1|25.0"]),
    ]

    with (
        warnings.catch_warnings(record=True) as caught,
        patch.object(mod.gs, "find_file", return_value={"file": "test_vec"}),
        patch.object(mod.gs, "vector_db", return_value={1: {"key": "cat"}}),
        patch.object(
            mod.gs, "vector_columns", return_value=["cat", "label"]
        ) as mock_cols,
        patch.object(mod.gs, "pipe_command", side_effect=pipes),
    ):
        warnings.simplefilter("always", ResourceWarning)
        mod.main()
        gc.collect()

    assert not [w for w in caught if issubclass(w.category, ResourceWarning)]
    mock_cols.assert_called_once_with(
        "test_vec", "1", getDict=False, stderr=subprocess.DEVNULL
    )
    assert all(p.exited and p.waited and p.stdout.closed for p in pipes)
    captured = capsys.readouterr()
    assert captured.out == "cat|label|area\n1|one|25.0\n"


def test_main_without_table_closes_pipes(capsys):
    """No-table mode closes v.category and v.to.db pipes cleanly."""
    mod = _load_v_report()
    pipes = [
        _FakePipe([b"1", b"2"]),
        _FakePipe([b"cat|area", b"1|10.0", b"2|20.0"]),
    ]

    with (
        warnings.catch_warnings(record=True) as caught,
        patch.object(mod.gs, "find_file", return_value={"file": "test_vec"}),
        patch.object(mod.gs, "vector_db", return_value={}),
        patch.object(mod.gs, "pipe_command", side_effect=pipes),
    ):
        warnings.simplefilter("always", ResourceWarning)
        mod.main()
        gc.collect()

    assert not [w for w in caught if issubclass(w.category, ResourceWarning)]
    assert all(p.exited and p.waited and p.stdout.closed for p in pipes)
    captured = capsys.readouterr()
    assert captured.out == "cat|area\n1|10.0\n2|20.0\n"


def test_main_closes_pipe_on_missing_key_column():
    """Fatal error during v.db.select iteration still closes the pipe."""
    mod = _load_v_report()
    select_pipe = _FakePipe([b"other_col", b"1"])

    with (
        patch.object(mod.gs, "find_file", return_value={"file": "test_vec"}),
        patch.object(mod.gs, "vector_db", return_value={1: {"key": "cat"}}),
        patch.object(mod.gs, "vector_columns", return_value=["other_col"]),
        patch.object(mod.gs, "pipe_command", return_value=select_pipe),
        patch.object(mod.gs, "fatal", side_effect=RuntimeError("missing key")),
        pytest.raises(RuntimeError, match="missing key"),
    ):
        mod.main()

    assert select_pipe.exited
    assert select_pipe.waited
    assert select_pipe.stdout.closed


def test_main_exits_on_nonzero_v_db_select_returncode():
    """Non-zero returncode from v.db.select exits after closing the pipe."""
    mod = _load_v_report()
    select_pipe = _FakePipe([b"cat", b"1"], returncode=1)

    with (
        patch.object(mod.gs, "find_file", return_value={"file": "test_vec"}),
        patch.object(mod.gs, "vector_db", return_value={1: {"key": "cat"}}),
        patch.object(mod.gs, "vector_columns", return_value=["cat"]),
        patch.object(mod.gs, "pipe_command", return_value=select_pipe),
        pytest.raises(SystemExit) as exc_info,
    ):
        mod.main()

    assert exc_info.value.code == 1
    assert select_pipe.exited
    assert select_pipe.stdout.closed


def test_main_real_popen_emits_no_resource_warning(capsys):
    """Real subprocess.Popen pipes are closed and waited without ResourceWarning."""
    mod = _load_v_report()
    real_pipes = [
        subprocess.Popen(
            [sys.executable, "-c", "print('cat\\n1')"],
            stdout=subprocess.PIPE,
        ),
        subprocess.Popen(
            [sys.executable, "-c", "print('cat|area\\n1|5.0')"],
            stdout=subprocess.PIPE,
        ),
    ]

    with (
        warnings.catch_warnings(record=True) as caught,
        patch.object(mod.gs, "find_file", return_value={"file": "test_vec"}),
        patch.object(mod.gs, "vector_db", return_value={1: {"key": "cat"}}),
        patch.object(mod.gs, "vector_columns", return_value=["cat"]),
        patch.object(mod.gs, "pipe_command", side_effect=real_pipes),
    ):
        warnings.simplefilter("always", ResourceWarning)
        mod.main()
        del real_pipes
        gc.collect()

    assert not [w for w in caught if issubclass(w.category, ResourceWarning)]
    captured = capsys.readouterr()
    assert captured.out == "cat|area\n1|5.0\n"
