# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test that trimming the output region of r.proj keeps the input data"""

import os
from pathlib import Path

import pytest

import grass.script as gs
from grass.tools import Tools


@pytest.mark.parametrize(
    ("source_epsg", "source_region", "epsg", "region", "method"),
    [
        # The centers of a single column of coarse cells lie on one line. The
        # parallel at the south edge bulges out between the cell corners.
        pytest.param(
            "4326",
            {"n": 60, "s": 40, "w": 10, "e": 20, "res": 10},
            "32633",
            {"n": 7000000, "s": 4000000, "w": 0, "e": 1000000, "res": 2000},
            "nearest",
            id="coarse_cells",
        ),
        # The input edge crosses the 180 degree meridian between two corners.
        pytest.param(
            "3995",
            {"n": 12e6, "s": -12e6, "w": -12e6, "e": 12e6, "res": 400000},
            "4326",
            {"n": 90, "s": -90, "w": -180, "e": 180, "res": 1},
            "nearest",
            id="around_pole",
        ),
        # The output cell centers lie on input grid lines, where lanczos needs
        # the most input cells around the output region.
        pytest.param(
            "32633",
            {"n": 5100000, "s": 5000000, "w": 400000, "e": 500000, "res": 1000},
            "32633",
            {"n": 5080000, "s": 5020000, "w": 420000, "e": 480000, "res": 2000},
            "lanczos",
            id="centers_on_grid_lines",
        ),
    ],
)
def test_trimming_keeps_data(
    tmp_path: Path,
    source_epsg: str,
    source_region: dict[str, float],
    epsg: str,
    region: dict[str, float],
    method: str,
) -> None:
    """The default output has as many cells with data as without trimming"""
    source = tmp_path / "source"
    destination = tmp_path / "destination"
    gs.create_project(source, epsg=source_epsg)
    with gs.setup.init(source, env=os.environ.copy()) as session:
        tools = Tools(session=session)
        tools.g_region(**source_region)
        tools.r_mapcalc(expression="constant = 1")

    gs.create_project(destination, epsg=epsg)
    with gs.setup.init(destination, env=os.environ.copy()) as session:
        tools = Tools(session=session, overwrite=True)
        tools.g_region(**region)
        cells = []
        for flags in ("", "n"):
            tools.r_proj(
                project="source",
                mapset="PERMANENT",
                input="constant",
                output="projected",
                method=method,
                flags=flags,
            )
            cells.append(tools.r_univar(map="projected", format="json")["n"])

        assert cells[1] > 0
        assert cells[0] == cells[1]


def test_print_bounds_include_edges(tmp_path: Path) -> None:
    """The bounds printed with -p reach where a parallel bulges out"""
    source = tmp_path / "source"
    destination = tmp_path / "destination"
    gs.create_project(source, epsg="4326")
    with gs.setup.init(source, env=os.environ.copy()) as session:
        tools = Tools(session=session)
        tools.g_region(n=60, s=40, w=10, e=20, res=10)
        tools.r_mapcalc(expression="constant = 1")

    gs.create_project(destination, epsg="32633")
    with gs.setup.init(destination, env=os.environ.copy()) as session:
        tools = Tools(session=session)
        bounds = tools.r_proj(
            project="source",
            mapset="PERMANENT",
            input="constant",
            flags="p",
            format="json",
        )
        # The southernmost point is on the central meridian (15 E) of UTM 33N,
        # between the cell corners.
        assert bounds["south"] == pytest.approx(4427757.2, abs=1)
