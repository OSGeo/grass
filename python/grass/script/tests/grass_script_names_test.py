# SPDX-License-Identifier: GPL-2.0-or-later
"""Tests for unique name generation and vector name legalization in grass.script."""

import os
import platform

import pytest

import grass.script as gs
from grass.script import legal_name, utils

LEGALIZE_CASES = [
    ("a", "a"),
    ("perfectly_valid_name", "perfectly_valid_name"),
    ("abc-def-1", "abc_def_1"),
    ("abc def 1", "abc_def_1"),
    ("abc@def", "abc_def"),
    ("abc_$def", "abc__def"),
    ("abc_>>>def<<<_!", "abc____def_____"),
    ("123456", "x123456"),
    ("_123456", "x_123456"),
    ("__abc__", "x__abc__"),
    ("125", "x125"),
    ("1a25g78g", "x1a25g78g"),
    ("_X1", "x_X1"),
    ("abøc", "ab_c"),
    ("øabc", "x_abc"),
    ("øaøbøcø", "x_a_b_c_"),
]


def test_append_node_pid():
    base_name = "tmp_abc"
    full_name = utils.append_node_pid(base_name)
    assert base_name in full_name
    assert len(full_name) > len(base_name)
    assert str(os.getpid()) in full_name
    assert utils.legalize_vector_name(platform.node()) in full_name
    assert legal_name(full_name)
    assert full_name == utils.append_node_pid(base_name), (
        "There should be no randomness or change."
    )


def test_append_uuid():
    base_name = "tmp_abc"
    full_name = utils.append_uuid(base_name)
    assert base_name in full_name
    assert len(full_name) > len(base_name)
    assert legal_name(full_name)
    assert full_name != utils.append_uuid(base_name)


@pytest.mark.parametrize(
    ("kwargs", "exact_length"),
    [
        ({"suffix_length": 10}, None),
        ({"total_length": 20}, 20),
    ],
)
def test_append_random(kwargs, exact_length):
    base_name = "tmp_abc"
    full_name = utils.append_random(base_name, **kwargs)
    assert base_name in full_name
    assert len(full_name) > len(base_name)
    if exact_length is not None:
        assert len(full_name) == exact_length
    else:
        assert len(full_name) >= len(base_name) + kwargs["suffix_length"]
    assert legal_name(full_name)
    assert full_name != utils.append_random(base_name, **kwargs)


def test_append_random_positional_arg():
    base_name = "tmp_abc"
    size = 10
    full_name = utils.append_random(base_name, size)
    assert base_name in full_name
    assert len(full_name) >= len(base_name) + size
    assert legal_name(full_name)
    assert full_name != utils.append_random(base_name, size)


@pytest.mark.parametrize(
    ("args", "kwargs", "match"),
    [
        (("tmp_abc", 10, 10), {}, "not both"),
        (("tmp_abc",), {"total_length": 4}, "total_length"),
        (("tmp_abc",), {}, "has to be provided"),
    ],
)
def test_append_random_invalid_args(args, kwargs, match):
    with pytest.raises(ValueError, match=match):
        utils.append_random(*args, **kwargs)


@pytest.mark.parametrize(("raw", "expected"), LEGALIZE_CASES)
def test_legalize_vector_name_is_legal_name(raw, expected):
    legalized = utils.legalize_vector_name(raw)
    assert legal_name(legalized)
    assert legalized == expected


@pytest.mark.parametrize(("raw", "expected"), LEGALIZE_CASES)
def test_legalize_vector_name_works_for_vector_table_column(
    empty_session, raw, expected
):
    legalized = utils.legalize_vector_name(raw)
    assert legalized == expected
    env = empty_session.env
    try:
        gs.run_command("v.edit", map=legalized, tool="create", env=env)
        gs.run_command("v.db.addtable", map=legalized, env=env)
        gs.run_command(
            "v.db.addcolumn",
            map=legalized,
            columns=f"{legalized} integer",
            env=env,
        )
    finally:
        gs.run_command(
            "g.remove", name=legalized, type="vector", flags="f", quiet=True, env=env
        )


def test_legalize_vector_name_diff_only_first_character():
    assert utils.legalize_vector_name("1800") != utils.legalize_vector_name("2800")


def test_legalize_vector_name_custom_prefix():
    name = "1800"
    prefix = "prefix_a1_"
    legalized = utils.legalize_vector_name(name, fallback_prefix=prefix)
    assert len(prefix) + len(name) == len(legalized)
    assert prefix in legalized


def test_legalize_vector_name_no_prefix():
    name = "1800"
    legalized = utils.legalize_vector_name(name, fallback_prefix="")
    assert len(name) == len(legalized)
