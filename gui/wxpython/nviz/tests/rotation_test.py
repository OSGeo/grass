# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests for NVIZ mouse rotation without a live OpenGL context."""

from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def rotate(monkeypatch):
    """Import the calculation without starting a GUI session."""
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]))
    from nviz.rotation import rotation_parameters  # noqa: PLC0415

    return rotation_parameters


@pytest.mark.parametrize("transform", [np.zeros((4, 4)), np.diag([1, 0, 1, 1])])
def test_singular_modelview(rotate, transform):
    """Ignore a singular frame and accept the next valid drag."""
    assert rotate(transform.ravel(order="F"), 3, 4, 899) is None
    assert rotate(np.eye(4).ravel(), 3, 4, 899) == pytest.approx((1, 4, 3, 0))


def test_rotated_view(rotate):
    """Undo a quarter turn about Y without translating the rotation axis."""
    transform = np.array([[0, 0, 1, 10], [0, 1, 0, 20], [-1, 0, 0, 30], [0, 0, 0, 1]])
    assert rotate(transform.ravel(order="F"), 3, 4, 899) == pytest.approx((1, 0, 3, 4))
