# SPDX-FileCopyrightText: 2027 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

import pytest

from grass.tools import Tools


@pytest.fixture
def session_with_series(session_in_mapset):
    """Session with a one-cell region and rasters with values 1, 2 and 6."""
    tools = Tools(session=session_in_mapset)
    tools.g_region(n=1, s=0, e=1, w=0, res=1)
    for name, value in (("a", 1), ("b", 2), ("c", 6)):
        tools.r_mapcalc(expression=f"{name} = {value}")
    return session_in_mapset


def kurtosis(session, inputs, **kwargs):
    """Return the kurtosis of the only cell in the region."""
    tools = Tools(session=session, overwrite=True)
    tools.r_series(input=inputs, output="kurtosis", method="kurtosis", **kwargs)
    return tools.r_univar(map="kurtosis", format="json")["mean"]


def test_equal_weights_match_no_weights(session_with_series):
    """Equal weights do not change the kurtosis."""
    # Deviations from the mean of 3 are -2, -1 and 3, so the kurtosis is
    # (98 / 3) / (14 / 3)^2 - 3 = -1.5.
    inputs = ["a", "b", "c"]
    assert kurtosis(session_with_series, inputs) == pytest.approx(-1.5)
    # Weights of 2 are used because r.series ignores weights which are all 1.
    weighted = kurtosis(session_with_series, inputs, weights=[2, 2, 2])
    assert weighted == pytest.approx(-1.5)


def test_weight_matches_repeated_input(session_with_series):
    """A weight of 2 is the same as using the input twice."""
    repeated = kurtosis(session_with_series, ["a", "b", "c", "c"])
    weighted = kurtosis(session_with_series, ["a", "b", "c"], weights=[1, 1, 2])
    assert weighted == pytest.approx(repeated)


def test_fractional_weights_match_integer_weights(session_with_series):
    """Only the ratios between the weights matter."""
    inputs = ["a", "b", "c"]
    integer = kurtosis(session_with_series, inputs, weights=[1, 1, 2])
    fractional = kurtosis(session_with_series, inputs, weights=[0.25, 0.25, 0.5])
    assert fractional == pytest.approx(integer)


def test_zero_weight_is_ignored(session_with_series):
    """An input with a weight of 0 does not change the result."""
    tools = Tools(session=session_with_series)
    tools.r_mapcalc(expression="d = 100")
    expected = kurtosis(session_with_series, ["a", "b", "c"], weights=[1, 1, 2])
    result = kurtosis(session_with_series, ["a", "b", "c", "d"], weights=[1, 1, 2, 0])
    assert result == pytest.approx(expected)


def test_null_is_skipped_with_its_weight(session_with_series):
    """A NULL cell does not change the result, whatever its weight is."""
    tools = Tools(session=session_with_series)
    tools.r_mapcalc(expression="d = null()")
    expected = kurtosis(session_with_series, ["a", "b", "c"], weights=[1, 1, 2])
    result = kurtosis(session_with_series, ["a", "b", "c", "d"], weights=[1, 1, 2, 5])
    assert result == pytest.approx(expected)


@pytest.mark.parametrize("second", ["2", "null()"])
def test_zero_variance_is_null(session_with_series, second):
    """Constant values or a single valid value give NULL."""
    tools = Tools(session=session_with_series, overwrite=True)
    tools.r_mapcalc(expression=f"d = {second}")
    tools.r_series(
        input=["b", "d"], output="kurtosis", method="kurtosis", weights=[1, 2]
    )
    stats = tools.r_univar(map="kurtosis", format="json")
    assert (stats["n"], stats["null_cells"]) == (0, 1)
