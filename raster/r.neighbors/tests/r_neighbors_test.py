# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of r.neighbors"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from grass.tools import Tools

if TYPE_CHECKING:
    from grass.experimental import TemporaryMapsetSession


def test_fewer_threads_than_nprocs(session_in_mapset: TemporaryMapsetSession) -> None:
    """All rows are computed when OpenMP starts fewer threads than nprocs"""
    env = session_in_mapset.env.copy()
    env["OMP_THREAD_LIMIT"] = "1"
    with Tools(env=env) as tools:
        result = tools.r_neighbors(
            input="rows_raster", output=np.array, method="average", nprocs=4
        )
    # The input holds the row number, so the edge rows average two rows.
    expected = np.array([1.5, 2, 3, 4, 4.5])
    np.testing.assert_allclose(result, np.repeat(expected[:, None], 6, axis=1))
