# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of the fixtures which report GUI errors"""

import shutil
import subprocess
import sys
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

pytest.importorskip("wx")

import wx  # noqa: E402


def test_event_handler_exception_is_reported(
    wx_app: wx.App, gui_errors: list[BaseException]
) -> None:
    """An exception in an event handler, which wxPython only prints, is kept"""

    def fail(event: wx.CommandEvent) -> None:
        msg = "handler failed"
        raise ValueError(msg)

    frame = wx.Frame(None)
    frame.Bind(wx.EVT_BUTTON, fail)
    frame.ProcessEvent(wx.CommandEvent(wx.wxEVT_BUTTON))
    frame.Destroy()

    assert [str(error) for error in gui_errors] == ["handler failed"]
    gui_errors.clear()


def test_modal_dialogs_are_cancelled_and_reported(
    wx_app: wx.App, gui_errors: list[BaseException]
) -> None:
    """Modal dialogs don't wait for a user"""
    assert wx.MessageBox("first") == wx.CANCEL
    dialog = wx.MessageDialog(None, "text", caption="second")
    assert dialog.ShowModal() == wx.ID_CANCEL
    dialog.Destroy()

    assert [str(error) for error in gui_errors] == [
        "Modal message box: first",
        "Modal dialog: second: text",
    ]
    gui_errors.clear()


def test_popup_menu_is_not_shown_and_reported(
    wx_app: wx.App, gui_errors: list[BaseException]
) -> None:
    """A popup menu, which would wait for a click, is not shown"""
    frame = wx.Frame(None)
    assert not frame.PopupMenu(wx.Menu())
    frame.Destroy()

    assert [str(error) for error in gui_errors] == ["Popup menu: Frame"]
    gui_errors.clear()


def test_print_dialog_is_not_shown_and_reported(
    wx_app: wx.App, gui_errors: list[BaseException]
) -> None:
    """The print dialog, which is not opened with ShowModal, is not shown"""
    assert not wx.Printer().Print(None, None, True)

    assert [str(error) for error in gui_errors] == ["Modal print dialog"]
    gui_errors.clear()


def test_thread_exception_is_reported(
    wx_app: wx.App, gui_errors: list[BaseException]
) -> None:
    """An exception in a thread is kept, but not the SystemExit of an abort"""

    def fail(error: BaseException) -> None:
        raise error

    for error in (ValueError("thread failed"), SystemExit()):
        thread = threading.Thread(target=fail, args=(error,))
        thread.start()
        thread.join()

    assert [str(error) for error in gui_errors] == ["thread failed"]
    gui_errors.clear()


LEFTOVER_ERROR_TEST = """\
import wx


def test_handler_fails(wx_app):
    def fail(event):
        raise ValueError("handler failed")

    frame = wx.Frame(None)
    frame.Bind(wx.EVT_BUTTON, fail)
    frame.ProcessEvent(wx.CommandEvent(wx.wxEVT_BUTTON))
    frame.Destroy()
"""


def test_error_left_in_the_list_fails_the_test(wx_app: wx.App, tmp_path: Path) -> None:
    """A test which does not clear the errors fails"""
    shutil.copy(Path(__file__).parents[1] / "conftest.py", tmp_path)
    (tmp_path / "leftover_test.py").write_text(LEFTOVER_ERROR_TEST)

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "no:cacheprovider",
            # pyproject.toml, which registers the marker, is not used here.
            "-o",
            "markers=needs_wx_app",
            "leftover_test.py",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1, result.stdout
    assert "ValueError: handler failed" in result.stdout


@pytest.fixture(scope="class")
def calls() -> Iterator[list[str]]:
    calls: list[str] = []
    yield calls
    assert calls == ["run"]


class TestPendingCalls:
    """A class, so that calls is checked right after the teardown of its only test"""

    def test_call_after_runs_in_its_own_test(
        self, wx_app: wx.App, calls: list[str]
    ) -> None:
        """A wx.CallAfter left by a test runs before the next test"""
        wx.CallAfter(calls.append, "run")
