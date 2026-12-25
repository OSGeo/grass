"""Tests for converting strings to datetime objects

This does not need a GRASS session or a temporal database.
"""

from datetime import datetime

import pytest

from grass.temporal.datetime_math import check_datetime_string


@pytest.mark.parametrize(
    ("time_string", "expected"),
    [
        ("2001-02", datetime(2001, 2, 1)),
        ("Feb 2001", datetime(2001, 2, 1)),
        ("2001-02-03", datetime(2001, 2, 3)),
        ("2001-02-03 04:05:06", datetime(2001, 2, 3, 4, 5, 6)),
    ],
)
def test_check_datetime_string_missing_day(time_string, expected) -> None:
    """A missing day is the first one, not the day of the current date"""
    pytest.importorskip("dateutil")
    assert check_datetime_string(time_string) == expected
