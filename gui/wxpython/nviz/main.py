"""
@package nviz.main

@brief Nviz (3D view) module

This module implements 3D visualization mode for map display.

Map Display supports standard 2D view mode ('mapdisp' module) and
2.5/3D mode ('nviz_mapdisp' module).

SPDX-FileCopyrightText: 2008, 2010-2011 GRASS Development Team
SPDX-License-Identifier: GPL-2.0-or-later

@author Martin Landa <landa.martin gmail.com> (Google SoC 2008/2010)
@author Anna Kratochvilova <KratochAnna seznam.cz> (Google SoC 2011)
"""

errorMsg = ""

try:
    from wx import glcanvas  # noqa: F401
    from nviz import mapwindow
    from nviz import tools
    from nviz import workspace
    from nviz import wxnviz  # noqa: F401

    haveNviz = True
except (ImportError, NameError, OSError, TypeError) as err:
    # The GUI imports this module at startup, so without a working 3D view it has
    # to go on and only report the reason.
    haveNviz = False
    errorMsg = err

if haveNviz:
    GLWindow = mapwindow.GLWindow
    NvizToolWindow = tools.NvizToolWindow
    NvizSettings = workspace.NvizSettings
else:
    GLWindow = None
    NvizToolWindow = None
    NvizSettings = None
