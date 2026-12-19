# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests for r.texture"""

import pytest


def test_difference_variance_with_8bit_range(session_tools):
    """Compute difference variance for a 0-255 checkerboard

    All pixel differences fall in one bin, so the result is
    (range^2 - 1) / range^4. The squared range used to overflow int for
    ranges above 215.
    """
    session_tools.r_mapcalc(expression="img = if((row() + col()) % 2 == 0, 0, 255)")
    session_tools.r_texture(input="img", output="t", method="dv", size=3)
    stats = session_tools.r_univar(map="t_DV", format="json")
    expected = (255**2 - 1) / 255**4
    assert stats["min"] == pytest.approx(expected, rel=1e-5)
    assert stats["max"] == pytest.approx(expected, rel=1e-5)
