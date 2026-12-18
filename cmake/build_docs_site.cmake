#[[
PURPOSE:    Build the documentation site and remove an incomplete site when
            the build fails. The help system uses the site whenever its
            directory exists, so an incomplete site would replace the pages
            the help system otherwise falls back to.
SPDX-FileCopyrightText: 2026 GRASS Development Team
SPDX-License-Identifier: GPL-2.0-or-later

PARAMS:     DOCS_DIR
            ZENSICAL
#]]

execute_process(
    COMMAND "${ZENSICAL}" build
    WORKING_DIRECTORY "${DOCS_DIR}"
    RESULT_VARIABLE status
)
if(NOT status EQUAL 0)
    file(REMOVE_RECURSE "${DOCS_DIR}/site")
    message(FATAL_ERROR "Building the documentation site failed")
endif()
