# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests for i.modis.qc"""

import pytest

from grass.tools import ToolError


def assert_flag(tools, value, expected, **options):
    """Run i.modis.qc on a constant QA value and check the extracted flag"""
    tools.r_mapcalc(expression=f"qa = {value}")
    tools.i_modis_qc(input="qa", output="flag", **options)
    stats = tools.r_univar(map="flag", format="json")
    assert stats["null_cells"] == 0
    assert (stats["min"], stats["max"]) == (expected, expected)


def test_mod09a1_modland_qa(tools):
    """Extract bits 0-1 and ignore the higher bits"""
    assert_flag(tools, 0b1110, 0b10, productname="mod09A1", qcname="modland_qa")


def test_mod09a1_data_quality(tools):
    """Extract bits 26-29 for band 7"""
    assert_flag(
        tools,
        (0b1101 << 26) | 0b11,
        0b1101,
        productname="mod09A1",
        qcname="data_quality",
        band=7,
    )


@pytest.mark.parametrize("product", ["mod13A2", "mod13Q1"])
@pytest.mark.parametrize(
    ("qcname", "value", "expected"),
    [
        ("vi_usefulness", 0b111101, 0b1111),
        ("mixed_clouds", 1 << 10, 1),
        ("possible_snow_ice", 1 << 14, 1),
        ("possible_shadow", 1 << 15, 1),
    ],
)
def test_mod13_flags(tools, product, qcname, value, expected):
    """Accept MOD13-only flags for both MOD13A2 and MOD13Q1"""
    assert_flag(tools, value, expected, productname=product, qcname=qcname)


def test_mod13_flag_rejected_for_other_product(tools):
    """Reject a MOD13-only flag for a product without it"""
    tools.r_mapcalc(expression="qa = 1")
    with pytest.raises(ToolError, match="only available for MOD13A2"):
        tools.i_modis_qc(
            input="qa", output="flag", productname="mod09A1", qcname="vi_usefulness"
        )
