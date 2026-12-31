# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests for wxGUI core.gcmd command execution helpers."""

import subprocess
import sys

import pytest

pytest.importorskip("wx")

pytestmark = pytest.mark.needs_solo_run


class FakePopen:
    """Minimal subprocess stand-in recording launch arguments."""

    def __init__(self, args, **kwargs):
        self.args = args
        self.kwargs = kwargs
        self.stdin = None
        self.stdout = None
        self.stderr = None
        self.returncode = 0

    def poll(self):
        return self.returncode


def _record_popen(launched):
    def fake_popen(args, **kwargs):
        proc = FakePopen(args, **kwargs)
        launched.append(proc)
        return proc

    return fake_popen


@pytest.mark.parametrize(
    ("cmd", "resolved", "expected_args"),
    [
        (
            ["r.mask", "raster=elevation"],
            {"r.mask": r"C:\grass\scripts\r.mask.py"},
            [sys.executable, r"C:\grass\scripts\r.mask.py", "raster=elevation"],
        ),
        (
            ["r.mask.bat", "-r"],
            {"r.mask": r"C:\grass\scripts\r.mask.py"},
            [sys.executable, r"C:\grass\scripts\r.mask.py", "-r"],
        ),
        (
            ["r.mask.BAT", "-r"],
            {"r.mask": r"C:\grass\scripts\r.mask.py"},
            [sys.executable, r"C:\grass\scripts\r.mask.py", "-r"],
        ),
        (
            ["mytool.bat", "arg"],
            {},
            ["mytool.bat", "arg"],
        ),
        (
            [r"C:\grass\bin\r.mask.bat", "-r"],
            {},
            [r"C:\grass\bin\r.mask.bat", "-r"],
        ),
        (
            ("r.mask", "-r"),
            {"r.mask": r"C:\grass\scripts\r.mask.py"},
            [sys.executable, r"C:\grass\scripts\r.mask.py", "-r"],
        ),
        (
            ["r.mask.py", "-r"],
            {"r.mask.py": r"C:\grass\scripts\r.mask.py"},
            [sys.executable, r"C:\grass\scripts\r.mask.py", "-r"],
        ),
        (
            ["g.region", "-p"],
            {},
            ["g.region", "-p"],
        ),
    ],
)
def test_command_thread_win32_preserves_cmd(
    gui_session, monkeypatch, cmd, resolved, expected_args
):
    """Windows script resolution does not mutate cmd and keeps non-GRASS .bat intact."""
    from core import gcmd  # noqa: PLC0415

    launched = []
    monkeypatch.setenv("GRASS_MESSAGE_FORMAT", "standard")
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(gcmd, "SCT_EXT", ".bat")
    monkeypatch.setattr(
        gcmd.grass, "get_real_command", lambda name: resolved.get(name, name)
    )
    monkeypatch.setattr(gcmd, "Popen", _record_popen(launched))

    original = list(cmd) if isinstance(cmd, list) else cmd
    thread = gcmd.CommandThread(cmd, stdout=None, stderr=None)
    thread.run()
    thread_cmd = thread.cmd
    del thread

    assert cmd == original
    assert thread_cmd == original
    assert len(launched) == 1
    assert launched[0].args == expected_args
    assert launched[0].kwargs["shell"] is True


def test_command_thread_non_win32_passes_copy(gui_session, monkeypatch):
    """Non-Windows launches pass a copy directly without invoking get_real_command."""
    from core import gcmd  # noqa: PLC0415

    launched = []

    def fail_if_called(_name):
        msg = "get_real_command should not run outside Windows"
        raise AssertionError(msg)

    monkeypatch.setenv("GRASS_MESSAGE_FORMAT", "standard")
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(gcmd.grass, "get_real_command", fail_if_called)
    monkeypatch.setattr(gcmd, "Popen", _record_popen(launched))

    cmd = ["g.region", "-p"]
    thread = gcmd.CommandThread(cmd, stdout=None, stderr=None)
    thread.run()
    del thread

    assert len(launched) == 1
    assert launched[0].args == ["g.region", "-p"]
    assert launched[0].args is not cmd
    assert launched[0].kwargs["shell"] is False


def test_command_thread_with_popen_win32_preserves_cmd(gui_session, monkeypatch):
    """Combined Windows script launch and shell escaping leave cmd untouched."""
    from core import gcmd  # noqa: PLC0415

    recorded_args = []

    def fake_super_init(self, args, **kwargs):
        recorded_args.append(args)
        self.stdin = None
        self.stdout = None
        self.stderr = None
        self.returncode = 0

    script_path = r"C:\grass\scripts\r.mask.py"
    monkeypatch.setenv("GRASS_MESSAGE_FORMAT", "standard")
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(gcmd, "is_mswindows", True)
    monkeypatch.setattr(gcmd, "SCT_EXT", ".bat")
    monkeypatch.setattr(
        gcmd.grass,
        "get_real_command",
        lambda name: script_path if name == "r.mask" else name,
    )
    monkeypatch.setattr(subprocess.Popen, "__init__", fake_super_init)
    monkeypatch.setattr(gcmd.Popen, "poll", lambda self: self.returncode)

    cmd = ["r.mask", "raster=a>1"]
    thread = gcmd.CommandThread(cmd, stdout=None, stderr=None)
    thread.run()
    thread_cmd = thread.cmd
    del thread

    assert cmd == ["r.mask", "raster=a>1"]
    assert thread_cmd == ["r.mask", "raster=a>1"]
    assert recorded_args == [[sys.executable, script_path, "raster=a^^^^^^^>1"]]
