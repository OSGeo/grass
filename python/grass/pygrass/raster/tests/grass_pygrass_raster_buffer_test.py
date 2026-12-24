# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test the Buffer class of PyGRASS"""

import pytest

from grass.pygrass.raster.buffer import Buffer


@pytest.mark.parametrize("mtype", ["CELL", "FCELL", "DCELL"])
def test_mtype(mtype):
    """Check that a buffer reports the map type it was created with"""
    assert Buffer((3,), mtype=mtype).mtype == mtype
