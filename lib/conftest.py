# SPDX-FileCopyrightText: 2026 Jal Patel
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Fixtures shared by tests of the libraries in lib"""

import pytest


@pytest.fixture
def libgis_without_session():
    """Let library functions that call G_debug() run without a GRASS session

    G_debug() takes the debug level from the DEBUG variable in the session's
    GISRC file. With no session, the GISRC environment variable is not set, so
    the lookup ends in G_fatal_error(), which exits the process the tests run
    in. The fixture is meant for code that never touches a project or mapset:
    instead of setting up a session just for G_debug(), it switches GISRC to
    memory mode, so libgis keeps the GISRC variables in memory and never looks
    for the file. Tools that may run without a valid mapset switch to memory
    mode too, see general/g.message/main.c and general/g.dirseps/main.c.

    Giving the tests a real session is not an equivalent fix. libgis reads the
    GISRC file on first use and keeps what it read until it is told to read it
    again with G__read_gisrc_path() and G__read_gisrc_env(), so later tests
    sharing the process would still see that session's project after it was
    gone.

    The mode is a process-wide setting of libgis, so it is restored when the
    test ends.
    """
    # Imported here rather than at the top: this file applies to every test
    # under lib, and importing grass.lib.gis initializes libgis.
    import grass.lib.gis as libgis

    previous_mode = libgis.G_get_gisrc_mode()
    libgis.G_set_gisrc_mode(libgis.G_GISRC_MODE_MEMORY)
    try:
        yield
    finally:
        libgis.G_set_gisrc_mode(previous_mode)
