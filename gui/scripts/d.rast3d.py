#!/usr/bin/env python3
#
############################################################################
#
# MODULE:       d.rast3d
#
# AUTHOR(S):    Martin Landa <landa.martin gmail.com>
#
# PURPOSE:	Wrapper for wxGUI to add 3D raster map into layer tree
#
# SPDX-FileCopyrightText: 2008, 2010 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later
#
#############################################################################

# %module
# % description: Displays a 3D raster map layer.
# % keyword: display
# % keyword: raster3d
# %end

# %option G_OPT_R3_MAP
# % description: 3D raster map to be displayed
# %end

import grass.script as gs

if __name__ == "__main__":
    gs.parser()
