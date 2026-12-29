# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""pytest fixtures for the wxPython GUI tests

The GUI modules need a GRASS session in the process environment when imported.
The tests need a display, which xvfb-run provides on Linux in CI.
"""

import os
import sys
import threading
import traceback
from collections.abc import Iterator
from types import TracebackType

import pytest

import grass.script as gs


def pytest_collection_modifyitems(items):
    """Mark the tests which use the wx.App to run them in their own process"""
    for item in items:
        fixtures = getattr(item, "fixturenames", ())
        if "gui_session" in fixtures:
            item.add_marker(pytest.mark.needs_solo_run)
        if "wx_app_instance" in fixtures:
            item.add_marker(pytest.mark.needs_wx_app)


@pytest.fixture(scope="module")
def gui_session(tmp_path_factory):
    """Session mirrored to os.environ with the GUI directory in sys.path

    The environment, sys.path and the imported GUI modules are restored at the
    end of the module. Tests using this fixture need needs_solo_run.
    """
    project = tmp_path_factory.mktemp("gui_project") / "xy_test"
    gs.create_project(project)
    with (
        pytest.MonkeyPatch.context() as monkeypatch,
        gs.setup.init(project, env=os.environ.copy()) as session,
    ):
        for name, value in session.env.items():
            monkeypatch.setenv(name, value)
        gui_dir = session.env["GRASS_GUIWXDIR"]
        monkeypatch.syspath_prepend(gui_dir)
        try:
            yield session
        finally:
            # Third-party modules are kept, they should not be imported twice.
            prefix = os.path.normcase(gui_dir) + os.sep
            for name, module in list(sys.modules.items()):
                file = getattr(module, "__file__", None)
                if file and os.path.normcase(file).startswith(prefix):
                    del sys.modules[name]


@pytest.fixture(scope="session")
def wx_app_instance():
    """The wx.App, kept for the whole session; tests use wx_app

    wxPython can reliably have only one application per process.
    """
    wx = pytest.importorskip("wx")
    if not wx.App.IsDisplayAvailable():
        # In CI, skipping would hide the tests: the step runs only these.
        if os.environ.get("CI"):
            pytest.fail("No display available for the GUI tests")
        pytest.skip("No display available for the GUI tests")
    app = wx.App()
    # Like the GUI, don't show the wxWidgets log messages: their dialog would
    # block a test or crash pytest at exit.
    log_was_enabled = wx.Log.EnableLogging(False)
    yield app
    # The destroyed windows are deleted by the wx cleanup at exit.
    for window in wx.GetTopLevelWindows():
        window.Destroy()
    wx.Log.EnableLogging(log_was_enabled)


@pytest.fixture
def gui_errors(
    wx_app_instance, monkeypatch: pytest.MonkeyPatch
) -> Iterator[list[BaseException]]:
    """Errors reported by the GUI, which fail the test

    wxPython only prints exceptions raised in event handlers, so does Python for
    those raised in threads, and a modal dialog, such as the one shown by GError,
    would wait for a user. Dialogs are cancelled instead. A test which expects an
    error removes it from the list.
    """
    errors: list[BaseException] = []
    pytest.importorskip("wx.adv")
    # Imported this way, type checkers know the types of the annotations.
    import wx  # noqa: PLC0415
    import wx.adv  # noqa: PLC0415

    def report(message: str) -> None:
        error = RuntimeError(message)
        # Not raised, so it has no traceback showing what opened the dialog.
        error.add_note("".join(traceback.format_stack(limit=8)[:-2]))
        errors.append(error)

    def message_box(message: str, *args: object, **kwargs: object) -> int:
        report(f"Modal message box: {message}")
        return wx.CANCEL

    def show_modal(dialog: object) -> int:
        # The print dialogs are not windows and have no title.
        title = dialog.GetTitle() if isinstance(dialog, wx.Dialog) else ""
        # The title of a message dialog is often only a short question.
        if isinstance(dialog, wx.MessageDialog):
            title = f"{title}: {dialog.GetMessage()}"
        report(f"Modal dialog: {title or type(dialog).__name__}")
        return wx.ID_CANCEL

    def run_wizard(wizard: wx.adv.Wizard, first_page: object) -> bool:
        report(f"Modal wizard: {wizard.GetTitle()}")
        return False

    def popup_menu(window: wx.Window, *args: object, **kwargs: object) -> bool:
        report(f"Popup menu: {type(window).__name__}")
        return False

    def print_dialog(printer: wx.Printer, *args: object, **kwargs: object) -> bool:
        report("Modal print dialog")
        return False

    def excepthook(
        _type: type[BaseException], value: BaseException, _tb: TracebackType | None
    ) -> None:
        errors.append(value)

    def thread_excepthook(args: threading.ExceptHookArgs) -> None:
        # SystemExit is how gThread stops an aborted command.
        if args.exc_value and not isinstance(args.exc_value, SystemExit):
            errors.append(args.exc_value)

    monkeypatch.setattr(sys, "excepthook", excepthook)
    monkeypatch.setattr(threading, "excepthook", thread_excepthook)
    monkeypatch.setattr(wx, "MessageBox", message_box)
    # wx.Printer.Print opens its dialog from C++, without calling ShowModal.
    monkeypatch.setattr(wx.Printer, "Print", print_dialog)
    # Some dialog classes, such as wx.MessageDialog, have their own ShowModal.
    for cls in list(vars(wx).values()):
        if isinstance(cls, type) and "ShowModal" in vars(cls):
            monkeypatch.setattr(cls, "ShowModal", show_modal)
    monkeypatch.setattr(wx.adv.Wizard, "RunWizard", run_wizard)
    monkeypatch.setattr(wx.Window, "PopupMenu", popup_menu)
    yield errors
    # Run the wx.CallAfter calls left by the test, not in the next test.
    wx.GetApp().ProcessPendingEvents()
    if errors:
        pytest.fail(
            "".join("".join(traceback.format_exception(error)) for error in errors),
            pytrace=False,
        )


@pytest.fixture
def wx_app(wx_app_instance, gui_errors):
    """The wx.App, for a test which fails on the errors reported by the GUI"""
    return wx_app_instance
