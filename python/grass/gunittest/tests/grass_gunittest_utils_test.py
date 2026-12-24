# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test utility functions of grass.gunittest"""

import builtins
import doctest
import sys

from grass.gunittest.utils import do_doctest_gettext_workaround


def test_doctest_gettext_workaround_keeps_translator(monkeypatch):
    """Check that a value shown by a doctest does not replace the _ function"""
    # Register the current values so that they are restored after the test.
    monkeypatch.setattr(sys, "displayhook", sys.displayhook)
    monkeypatch.setattr(sys, "__displayhook__", sys.__displayhook__)
    monkeypatch.setitem(builtins.__dict__, "_", None)

    do_doctest_gettext_workaround()
    test = doctest.DocTestParser().get_doctest(
        ">>> 1 + 1\n2\n>>> _('text')\n'text'\n", {}, "example", None, None
    )
    assert doctest.DocTestRunner().run(test).failed == 0
