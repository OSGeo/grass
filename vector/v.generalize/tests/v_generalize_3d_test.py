# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Test v.generalize with 3D maps"""

import io


def test_centroid_below_boundaries_stays_inside(tools):
    """The centroid test uses x and y only, as topology is 2D

    The centroid lies below the boundaries of a 3D map. Simplifying the
    boundary with the spike would leave the centroid outside its area, so
    the boundary must not be modified.
    """
    tools.v_in_ascii(
        input=io.StringIO(
            "B 5\n 0 100 100\n 40 100 100\n 50 130 100\n 60 100 100\n 100 100 100\n"
            "B 4\n 100 100 100\n 100 0 100\n 0 0 100\n 0 100 100\n"
            "C 1 1\n 50 120 0\n 1 1\n"
        ),
        output="spike_3d",
        format="standard",
        flags="nz",
    )
    result = tools.v_generalize(
        input="spike_3d", output="spike_3d_output", method="douglas", threshold=40
    )
    assert "1 boundaries were not modified" in result.stderr
    info = tools.v_what(
        map="spike_3d_output", coordinates=(50, 120), type="area", format="json"
    )
    assert info.json[0]["data"][0]["category"] == 1
