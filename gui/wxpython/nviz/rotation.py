# SPDX-License-Identifier: GPL-2.0-or-later

"""Convert mouse drags to NVIZ scene rotations."""

from math import hypot

import numpy as np


def rotation_parameters(modelview, dx, dy, width):
    """Return the angle and scene axis, or None if the transform is singular."""
    # OpenGL stores columns consecutively. The axis is a direction, so its
    # homogeneous coordinate is zero to exclude the camera translation.
    transform = np.asarray(modelview).reshape((4, 4), order="F")
    try:
        x, y, z, _ = np.linalg.solve(transform, (dy, dx, 0.0, 0.0))
    except np.linalg.LinAlgError:
        return None
    return hypot(dx, dy) / (width + 1) * 180.0, x, y, z
