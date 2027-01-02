# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of r.mfilter"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import pytest

from grass.tools import Tools

if TYPE_CHECKING:
    from pathlib import Path

    from grass.experimental import TemporaryMapsetSession


@pytest.mark.parametrize("thread_limit", ["1", "2"])
def test_fewer_threads_than_nprocs(
    session_in_mapset: TemporaryMapsetSession, tmp_path: Path, thread_limit: str
) -> None:
    """All rows are filtered when OpenMP starts fewer threads than nprocs"""
    env = session_in_mapset.env.copy()
    env["OMP_THREAD_LIMIT"] = thread_limit
    filter_file = tmp_path / "below.txt"
    filter_file.write_text("MATRIX 3\n0 0 0\n0 0 0\n1 1 1\nDIVISOR 3\nTYPE P\n")
    with Tools(env=env) as tools:
        result = tools.r_mfilter(
            input="rows_raster", output=np.array, filter=filter_file, nprocs=4
        )
    # The filter averages the row below, so inner cells differ from the input,
    # which holds the row number. Border cells are copied from the input.
    expected = np.repeat(np.arange(1, 6)[:, None], 6, axis=1)
    expected[1:4, 1:5] += 1
    np.testing.assert_allclose(result, expected)
