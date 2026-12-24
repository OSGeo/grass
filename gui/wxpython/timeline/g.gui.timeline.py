#!/usr/bin/env python3
############################################################################
#
# MODULE:    g.gui.timeline.py
# AUTHOR(S): Anna Kratochvilova
# PURPOSE:   Timeline Tool is a wxGUI component (based on matplotlib)
#            which allows the user to compare temporal datasets' extents.
# SPDX-FileCopyrightText: 2012-13 Anna Kratochvilova
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later
#
############################################################################

# %module
# % description: Allows comparing temporal datasets by displaying their temporal extents in a plot.
# % keyword: general
# % keyword: GUI
# % keyword: temporal
# % keyword: plot
# %end
# %option G_OPT_STDS_INPUTS
# % required: no
# %end
# %flag
# % key: 3
# % description: Show also 3D plot of spatio-temporal extents
# %end

import traceback

import grass.script as gs


def main():
    options, flags = gs.parser()

    import wx

    from grass.script.setup import set_gui_path

    set_gui_path()

    try:
        from timeline.frame import TimelineFrame
    except ImportError as e:
        # TODO: why do we need this special check here, the reason of error
        # is wrong installation or something, no need to report this to the
        # user in a nice way
        gs.fatal("".join(traceback.format_exception_only(e)))

    datasets = options["inputs"].strip().split(",")
    datasets = [data for data in datasets if data]
    view3d = flags["3"]

    app = wx.App()
    frame = TimelineFrame(
        parent=None,
        title=_("Timeline Tool - GRASS"),
    )
    frame.SetDatasets(datasets)
    frame.Show3D(view3d)
    frame.Show()
    app.MainLoop()


if __name__ == "__main__":
    main()
