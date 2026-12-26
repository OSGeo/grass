"""Tests for the format of datetime increment strings

This does not need a GRASS session or a temporal database.
"""

from datetime import datetime

import pytest

from grass.temporal import datetime_math


@pytest.mark.parametrize("increment", ["1 day 2 hours", "1 day, 2 hours 3", "1"])
def test_increment_missing_comma_is_an_error(monkeypatch, increment) -> None:
    """Units without a comma in between are reported, not silently ignored"""
    errors = []

    class Messenger:
        def error(self, message):
            errors.append(message)

    monkeypatch.setattr(datetime_math, "get_tgis_message_interface", Messenger)
    start = datetime(2001, 1, 1)
    assert datetime_math.increment_datetime_by_string(start, increment) is None
    assert len(errors) == 1


def test_increment_extra_whitespace() -> None:
    assert datetime_math.increment_datetime_by_string(
        datetime(2001, 1, 1), "1  day,  2 hours "
    ) == datetime(2001, 1, 2, 2)
