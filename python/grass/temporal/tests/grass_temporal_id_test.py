"""Tests for temporal map ID parsing and construction."""

import pytest

from grass.temporal import AbstractMapDataset, build_id, qualify_id, split_name


@pytest.mark.parametrize(
    ("name", "layer", "mapset", "expected"),
    [
        ("roads", None, None, ("roads", None, None)),
        ("roads", 2, "work", ("roads", 2, "work")),
        ("roads:3", 2, "work", ("roads", "3", "work")),
        ("roads@other", 2, "work", ("roads", 2, "other")),
        ("roads:3@other", 2, "work", ("roads", "3", "other")),
        ("rain.band@other", None, "work", ("rain.band", None, "other")),
    ],
)
def test_split_name(name, layer, mapset, expected):
    assert split_name(name, layer=layer, mapset=mapset) == expected
    assert AbstractMapDataset.split_name(name, layer=layer, mapset=mapset) == expected


@pytest.mark.parametrize(
    ("name", "mapset", "layer", "expected"),
    [
        ("rain", "work", None, "rain@work"),
        ("roads", "work", 2, "roads:2@work"),
        ("roads:3", "work", 2, "roads:3@work"),
        ("roads@other", "work", None, "roads@other"),
        ("roads:3@other", "work", 2, "roads:3@other"),
        ("rain.band@other", "work", None, "rain.band@other"),
    ],
)
def test_build_id(name, mapset, layer, expected):
    assert build_id(name, mapset, layer) == expected
    assert AbstractMapDataset.build_id(name, mapset, layer) == expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("rain", "rain@work"),
        ("roads:2", "roads:2@work"),
        ("rain@other", "rain@other"),
        ("roads:2@other", "roads:2@other"),
        ("rain@other@extra", "rain@other@extra"),
    ],
)
def test_qualify_id(name, expected):
    assert qualify_id(name, "work") == expected
