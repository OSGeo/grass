# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later
"""Tests for grass.script.core._make_val."""

import pytest

from grass.script.core import _make_val


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (b"text", "text"),
        ("text", "text"),
        (123, "123"),
        (1.23, "1.23"),
        (None, "None"),
        (("text", "text", 123, 1.23), "text,text,123,1.23"),
    ],
)
def test_make_val(value, expected):
    """Check that _make_val converts supported values to strings."""
    assert _make_val(value) == expected
