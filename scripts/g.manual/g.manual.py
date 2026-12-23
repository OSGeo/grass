#!/usr/bin/env python3

############################################################################
#
# MODULE:       g.manual
# AUTHOR(S):    Markus Neteler
#               Converted to Python by Glynn Clements
# PURPOSE:      Display the HTML/MAN pages
# SPDX-FileCopyrightText: 2003-2015 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later
#
#############################################################################

# %module
# % description: Displays the manual pages of GRASS modules.
# % keyword: general
# % keyword: manual
# % keyword: help
# %end
# %flag
# % key: i
# % description: Display index
# % suppress_required: yes
# %end
# %flag
# % key: t
# % description: Display topics
# % suppress_required: yes
# %end
# %flag
# % key: m
# % description: Display as MAN text page instead of HTML page in browser
# %end
# %flag
# % key: o
# % label: Display online manuals instead of locally installed
# % description: Use online manuals available at https://grass.osgeo.org website. This flag has no effect when displaying MAN text pages.
# %end
# %option
# % key: entry
# % type: string
# % description: Manual entry to be displayed
# % required : yes
# %end

import sys
import os
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

import webbrowser

from grass.script.utils import basename
from grass.script import core as grass

# Seconds to wait for an answer of the online manual about one page.
ONLINE_TIMEOUT = 5


def online_manual_url():
    """Return URL of the online manual of the running version"""
    major, minor = grass.version()["version"].split(".")[:2]
    return f"https://grass.osgeo.org/grass{major}{minor}/manuals"


def find_online_page(entry):
    """Return URL of the page in the online manual or None

    The pages of the addons from the official repository are in
    a subdirectory. Other addons have no page online.
    """
    base = online_manual_url()
    name = quote(entry)
    for url in [f"{base}/{name}.html", f"{base}/addons/{name}.html"]:
        try:
            with urlopen(Request(url, method="HEAD"), timeout=ONLINE_TIMEOUT):
                return url
        except HTTPError:
            # The server answered, so it can be asked about the next place.
            continue
        except (OSError, HTTPException):
            # Without connection, the next request would only wait again.
            return None
    return None


def interactive_terminal():
    """Return True if the tool runs in a terminal where a pager can be used

    The GUI runs the tool with a part of the streams inherited from
    the terminal it was started from, where a pager would block the GUI.
    """
    return all(stream.isatty() for stream in (sys.stdin, sys.stdout, sys.stderr))


def find_html_page(entry):
    """Return URL of the HTML page to display or None

    The locally built documentation site is preferred, but it may not be
    there at all, it has no pages of addons, and it misses a tool compiled
    after the site was built. The online manual covers these cases.
    """
    if not flags["o"]:
        path = Path(gisbase, "docs", "mkdocs", "site", f"{entry}.html")
        if path.exists():
            return path.as_uri()
    return find_online_page(entry)


def start_browser(entry):
    if (
        browser
        and browser not in {"xdg-open", "start"}
        and not grass.find_program(browser)
    ):
        grass.fatal(_("Browser '%s' not found") % browser)

    url_path = find_html_page(entry)
    if not url_path:
        if flags["o"]:
            grass.fatal(
                _("Online manual page for '{}' not found or not reachable").format(
                    entry
                )
            )
        if not interactive_terminal():
            grass.fatal(
                _("No HTML manual page for '{}' locally or online").format(entry)
            )
        grass.warning(
            _(
                "No HTML manual page for '{}' locally or online,"
                " displaying the MAN text page instead"
            ).format(entry)
        )
        # This replaces the process with man or ends with an error.
        start_man(entry)
        return

    if browser and browser not in {"xdg-open", "start"}:
        webbrowser.register(browser_name, None)

    grass.verbose(
        _("Starting browser '%(browser)s' for manual entry '%(entry)s'...")
        % {"browser": browser_name, "entry": entry}
    )

    try:
        webbrowser.open(url_path)
    except Exception:
        grass.fatal(
            _("Error starting browser '%(browser)s' for HTML file '%(path)s'")
            % {"browser": browser, "path": url_path}
        )


def start_man(entry):
    path = os.path.join(gisbase, "docs", "man", "man1", entry + ".1")
    if not Path(path).exists() and os.getenv("GRASS_ADDON_BASE"):
        path = os.path.join(
            os.getenv("GRASS_ADDON_BASE"), "docs", "man", "man1", entry + ".1"
        )

    for ext in ["", ".gz", ".bz2"]:
        if Path(path + ext).exists():
            try:
                os.execlp("man", "man", path + ext)  # nosec B607: runs the user's system "man" (PATH lookup intended)
            except OSError:
                grass.fatal(_("Error starting 'man' for '%s'") % path)
    grass.fatal(_("No manual page entry for '%s'") % entry)


def main():
    global gisbase, browser, browser_name

    if flags["i"] and flags["t"]:
        grass.fatal(_("Flags -%c and -%c are mutually exclusive") % ("i", "t"))

    special = None
    if flags["i"]:
        special = "index"
    elif flags["t"]:
        special = "topics"

    start = start_man if flags["m"] else start_browser

    entry = options["entry"]
    gisbase = os.environ["GISBASE"]
    browser = os.getenv("GRASS_HTML_BROWSER", "")

    if sys.platform == "darwin":
        # hack for MacOSX
        browser_name = os.getenv("GRASS_HTML_BROWSER_MACOSX", "..").split(".")[2]
    elif sys.platform == "cygwin":
        # hack for Cygwin
        browser_name = basename(browser, "exe")
    else:
        browser_name = basename(browser)

    # keep order!
    # first test for index...
    if special:
        start(special)
    else:
        start(entry)

    return 0


if __name__ == "__main__":
    options, flags = grass.parser()
    sys.exit(main())
