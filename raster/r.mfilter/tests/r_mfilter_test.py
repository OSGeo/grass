# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of r.mfilter"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from grass.tools import Tools

if TYPE_CHECKING:
    from pathlib import Path

    from grass.experimental import TemporaryMapsetSession


def test_fewer_threads_than_nprocs(
    session_in_mapset: TemporaryMapsetSession, tmp_path: Path
) -> None:
    """All rows are filtered when OpenMP starts fewer threads than nprocs"""
    env = session_in_mapset.env.copy()
    env["OMP_THREAD_LIMIT"] = "1"
    filter_file = tmp_path / "average.txt"
    filter_file.write_text("MATRIX 3\n1 1 1\n1 1 1\n1 1 1\nDIVISOR 9\nTYPE P\n")
    with Tools(env=env) as tools:
        result = tools.r_mfilter(
            input="rows_raster", output=np.array, filter=filter_file, nprocs=4
        )
    # The input holds the row number, which the average of a 3x3 window keeps.
    # Border cells are copied from the input.
    expected = np.arange(1, 6)
    np.testing.assert_allclose(result, np.repeat(expected[:, None], 6, axis=1))
