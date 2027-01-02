# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later
"""Test reading a damaged run-length encoded raster row"""

import os
from pathlib import Path

import pytest

import grass.script as gs
from grass.exceptions import CalledModuleError
from grass.tools import Tools


@pytest.mark.parametrize("repeat", [1, 255])
def test_row_with_wrong_number_of_cells(tmp_path: Path, repeat: int) -> None:
    """Runs shorter or longer than the row are an error, not a buffer overflow"""
    project = tmp_path / "test"
    gs.create_project(project)
    with gs.setup.init(project, env=os.environ.copy()) as session:
        session.env["GRASS_COMPRESSOR"] = "RLE"
        # Progress output would get mixed into the error message being matched.
        tools = Tools(session=session, superquiet=True)
        tools.g_region(n=20, s=0, e=20, w=0, rows=20, cols=20)
        tools.r_mapcalc(expression="data = 1")
        path = Path(
            tools.g_findfile(file="data", element="cell", format="json")["file"]
        )
        # The undamaged rows are read without an error.
        assert tools.r_univar(map="data", nprocs=1, format="json")["sum"] == 400
        data = bytearray(path.read_bytes())
        # The file starts with the size of a row offset and then the offsets.
        # A row is the number of bytes per cell followed by the runs, here one.
        start = int.from_bytes(data[1 : 1 + data[0]], "big")
        assert data[start : start + 3] == bytes([1, 20, 1])
        data[start + 1] = repeat
        path.write_bytes(data)
        with pytest.raises(CalledModuleError, match="Error uncompressing"):
            tools.r_univar(map="data", nprocs=1)
