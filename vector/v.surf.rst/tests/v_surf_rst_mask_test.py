# SPDX-FileCopyrightText: 2026 Vaclav Petras
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of v.surf.rst with the mask option"""

import numpy as np
import pytest

from grass.tools import Tools

OUTPUTS = ("elevation", "slope", "aspect", "pcurvature", "tcurvature", "mcurvature")


@pytest.fixture
def tools(xy_dataset_session):
    """Tools in a session with random points with values in column z"""
    tools = Tools(session=xy_dataset_session)
    tools.g_region(s=0, n=30, w=0, e=30, res=1)
    tools.v_random(
        output="points",
        npoints=100,
        seed=1,
        column="z",
        column_type="double",
        zmin=0,
        zmax=10,
    )
    return tools


def surfaces(tools, **kwargs):
    """Return all raster outputs as arrays"""
    arrays = tools.v_surf_rst(
        input="points",
        zcolumn="z",
        **dict.fromkeys(OUTPUTS, np.array),
        **kwargs,
    )
    return dict(zip(OUTPUTS, arrays, strict=True))


def test_mask_of_whole_region(tools):
    """A mask over the whole region gives the outputs computed without it.

    The cells along the north and east edges of the region also need the
    mask read at their own cell, not at a cell outside the region.
    """
    tools.r_mapcalc(expression="ones = 1")
    unmasked = surfaces(tools)
    masked = surfaces(tools, mask="ones")
    for name in OUTPUTS:
        np.testing.assert_array_equal(masked[name], unmasked[name], err_msg=name)
