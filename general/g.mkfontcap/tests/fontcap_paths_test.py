# Copyright (C) 2026 by the GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Check that the font list uses fonts from the current installation."""

import os
from pathlib import Path

import grass.script as gs
from grass.tools import Tools


def test_stroke_font_paths(tmp_path):
    """Installed stroke fonts must not depend on the build directory."""
    project = tmp_path / "project"
    gs.create_project(project)
    with gs.setup.init(project, env=os.environ.copy()) as session:
        font_dir = Path(session.env["GRASS_FONTSDIR"])
        fontcap = Path(session.env["GRASS_ETCDIR"]) / "fontcap"
        entries = [
            line.split("|") for line in fontcap.read_text(encoding="utf-8").splitlines()
        ]
        stroke_fonts = [entry for entry in entries if entry[2] == "0"]
        font_maps = set(font_dir.glob("*.hmp"))
        assert font_maps
        assert {Path(entry[3]) for entry in stroke_fonts} == font_maps

        env = session.env.copy()
        env.pop("GRASS_FONT_CAP", None)
        env["GRASS_RENDER_IMMEDIATE"] = "png"
        env["GRASS_RENDER_FILE"] = str(tmp_path / "fonts.png")
        with Tools(env=env) as tools:
            fonts = tools.d_font(flags="l").text.splitlines()
        assert {entry[0] for entry in stroke_fonts} <= set(fonts)
