# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests for the GRASS project wizard."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

wx = pytest.importorskip("wx")


@pytest.mark.needs_solo_run
def test_epsg_transform_dialog_parent(gui_session, wx_app, monkeypatch):
    """The transformation dialog belongs to the wizard that displays the EPSG page."""
    from location_wizard import wizard  # noqa: PLC0415

    transforms = "---\n1\nExample transformation"
    monkeypatch.setattr(wizard, "RunCommand", Mock(return_value=transforms))
    dialog = Mock()
    dialog.return_value.ShowModal.return_value = wx.ID_CANCEL
    monkeypatch.setattr(wizard, "SelectTransformDialog", dialog)

    window = wizard.WizardWithHelpButton(None, wx.ID_ANY, "Project wizard")
    try:
        page = wizard.EPSGPage(window, SimpleNamespace(parent=None))
        page.epsgcode = 6543
        event = wx.adv.WizardEvent(direction=True, page=page)
        page.OnPageChanging(event)
        dialog.assert_called_once_with(window, transforms=transforms)
        assert not event.IsAllowed()
    finally:
        window.Destroy()
        # Process deferred window destruction before wx.App shuts down.
        wx_app.Yield()
