# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of the functions for generating release notes"""

import importlib.util
from pathlib import Path

import pytest

pytest.importorskip("requests")
pytest.importorskip("yaml")

UTILS = Path(__file__).parents[1]
PR_URL = "https://github.com/OSGeo/grass/pull"


@pytest.fixture(scope="module")
def notes():
    """Provide the script as a module"""
    spec = importlib.util.spec_from_file_location(
        "generate_release_notes", UTILS / "generate_release_notes.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_shorten_pr_links(notes):
    """Check that only PRs of the main repository get the number as text"""
    addons_url = "https://github.com/OSGeo/grass-addons/pull/3"
    assert notes.shorten_pr_links(f"{PR_URL}/1, {PR_URL}/20, {addons_url}") == (
        f"[#1]({PR_URL}/1), [#20]({PR_URL}/20), {addons_url}"
    )


def test_category_folded(notes, monkeypatch, capsys):
    """Check that only a category with fold is folded"""
    # The list of bots is read relative to the top directory.
    monkeypatch.chdir(UTILS.parent)
    categories = [{"title": "Packaging", "fold": True}, {"title": "Tools"}]
    changes = {"Packaging": ["build: A by @x in 1"], "Tools": ["r.x: B by @x in 2"]}
    notes.print_by_category(changes, categories)
    packaging, tools = capsys.readouterr().out.split("### Tools")
    assert "<summary>Show changes</summary>" in packaging
    assert "build: A" in packaging
    assert "<details>" not in tools


@pytest.mark.parametrize(("extra", "warns"), [(0, False), (1, True)])
def test_warning_for_long_text(notes, capsys, extra, warns):
    """Check that only a text over the limit of GitHub gives a warning"""
    notes.check_length("x" * (notes.MAX_TEXT_LENGTH + extra))
    assert ("WARNING" in capsys.readouterr().err) == warns
