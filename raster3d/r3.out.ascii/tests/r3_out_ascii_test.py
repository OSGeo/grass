# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test r3.out.ascii and r3.in.ascii

The reference files in the data directory come from the former shell test.
test_{float,double}_<variant>.ref is the expected r3.out.ascii output of
volume_{float,double}_null.
"""

import os
from pathlib import Path

import pytest

import grass.script as gs
from grass.tools import Tools

DATA_DIR = Path(__file__).parent / "data"

# Reference name suffix, r3.out.ascii flags, precision, and null value
VARIANTS = [
    ("nsbt_null", "", 0, "*"),
    ("snbt_null", "r", 0, "*"),
    ("nstb_null", "d", 0, "*"),
    ("sntb_null", "rd", 0, "*"),
    ("nsbt_null_prec5", "", 5, "-1000"),
    ("sntb_null_prec8", "rd", 8, "-2000"),
    ("nsbt_null_no_header", "h", 3, "*"),
    ("nsbt_null_grass6_comp_1", "c", 3, "*"),
    # Row and depth order are ignored with the grass6 compatibility flag.
    ("nsbt_null_grass6_comp_2", "cr", 3, "*"),
    ("nsbt_null_grass6_comp_3", "crd", 3, "*"),
]

# Exported double variants which are imported again, and their null value
IMPORTS = [
    ("nsbt_null", "*"),
    ("snbt_null", "*"),
    ("nstb_null", "*"),
    ("sntb_null", "*"),
    ("nsbt_null_prec5", "-1000"),
    ("sntb_null_prec8", "-2000"),
    ("nsbt_null_grass6_comp_1", None),
]


@pytest.fixture(scope="module")
def volume_session(tmp_path_factory):
    """Session with float and double 3D rasters containing nulls (scope: module)"""
    project = tmp_path_factory.mktemp("r3_out_ascii") / "xy_test"
    gs.create_project(project)
    with (
        gs.setup.init(project, env=os.environ.copy()) as session,
        Tools(session=session) as tools,
    ):
        tools.g_region(s=0, n=80, w=0, e=120, b=0, t=50, res=10, res3=10, flags="3")
        tools.r3_mapcalc(expression="volume_float = float(col() + row() + depth())")
        tools.r3_mapcalc(expression="volume_double = double(col() + row() + depth())")
        for kind in ("float", "double"):
            tools.r3_mapcalc(
                expression=f"volume_{kind}_null = "
                f"if(row() == 1 || row() == 5, null(), volume_{kind})"
            )
        yield session


@pytest.mark.parametrize("kind", ["float", "double"])
@pytest.mark.parametrize(("variant", "flags", "precision", "null"), VARIANTS)
def test_export_matches_reference(
    volume_session, tmp_path, kind, variant, flags, precision, null
):
    """Exported text matches the reference file"""
    tools = Tools(session=volume_session)
    output = tmp_path / "out.txt"
    tools.r3_out_ascii(
        input=f"volume_{kind}_null",
        output=output,
        precision=precision,
        null_value=null,
        flags=flags,
    )
    reference = DATA_DIR / f"test_{kind}_{variant}.ref"
    assert output.read_text() == reference.read_text()


@pytest.mark.parametrize(("variant", "null"), IMPORTS)
def test_import_matches_reference(volume_session, variant, null):
    """Imported reference text gives the same map as volume_double_null"""
    tools = Tools(session=volume_session)
    tools.r3_in_ascii(
        input=DATA_DIR / f"test_double_{variant}.ref",
        output="test_double_nsbt_null",
        null_value=null,
        overwrite=True,
    )
    data = tools.r3_out_ascii(input="test_double_nsbt_null", precision=0).stdout
    assert data == (DATA_DIR / "test_double_nsbt_null.ref").read_text()


def test_large_export_import(tmp_path):
    """Large map can be exported and imported again"""
    project = tmp_path / "xy_test"
    gs.create_project(project)
    with (
        gs.setup.init(project, env=os.environ.copy()) as session,
        Tools(session=session) as tools,
    ):
        tools.g_region(s=0, n=800, w=0, e=1200, b=0, t=50, res=10, res3=1.5, flags="3")
        tools.r3_mapcalc(
            expression="volume_double_large = double(col() + row() + depth())"
        )
        tools.r3_mapcalc(
            expression="volume_double_null_large = "
            "if(row() == 1 || row() == 5, null(), volume_double_large)"
        )
        output = tmp_path / "large.txt"
        tools.r3_out_ascii(
            input="volume_double_null_large",
            output=output,
            precision=0,
            null_value="*",
        )
        tools.r3_in_ascii(
            input=output, output="test_double_nsbt_null_large", null_value="*"
        )
        info = tools.r3_info(
            map="test_double_nsbt_null_large", flags="g", format="json"
        )
        assert (info["rows"], info["cols"], info["depths"]) == (533, 800, 33)
