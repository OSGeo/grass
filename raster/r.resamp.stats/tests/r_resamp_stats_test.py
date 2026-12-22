# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

import pytest

from grass.tools import Tools


@pytest.fixture
def session_with_blocks(session_in_mapset):
    """Session with an 8x8 raster to be resampled to 2x2 cells.

    Each output cell covers 4x4 input cells whose 16 values are the block
    minimum plus 0-3, 10-13, 20-23 and 30-33. The block minimums are 0, 4, 40
    and 44.
    """
    tools = Tools(session=session_in_mapset)
    tools.g_region(n=8, s=0, e=8, w=0, res=1)
    tools.r_mapcalc(expression="blocks = (col() - 1) * 10 + (row() - 1)")
    tools.g_region(n=8, s=0, e=8, w=0, res=4)
    return session_in_mapset


def test_fractional_quantile(session_with_blocks):
    """A quantile of 0.25 is not truncated to 0, which would give the minimum."""
    tools = Tools(session=session_with_blocks)
    tools.r_resamp_stats(
        input="blocks", output="quantile", method="quantile", quantile=0.25
    )
    stats = tools.r_univar(map="quantile", format="json")
    # The quantile interpolates between the sorted values. Position
    # 0.25 * 15 = 3.75 is three quarters of the way from the 4th value (3) to
    # the 5th (10), which is the block minimum plus 8.25.
    assert (stats["n"], stats["min"], stats["max"], stats["sum"]) == (
        4,
        pytest.approx(8.25),
        pytest.approx(52.25),
        pytest.approx(121),
    )


def test_default_quantile_is_median(session_with_blocks):
    """The default quantile of 0.5 gives the same result as the median."""
    tools = Tools(session=session_with_blocks)
    tools.r_resamp_stats(input="blocks", output="quantile", method="quantile")
    tools.r_resamp_stats(input="blocks", output="median", method="median")
    quantile = tools.r_univar(map="quantile", format="json")
    median = tools.r_univar(map="median", format="json")
    assert quantile["min"] == pytest.approx(median["min"])
    assert quantile["max"] == pytest.approx(median["max"])
    assert quantile["sum"] == pytest.approx(median["sum"])
