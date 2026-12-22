# SPDX-FileCopyrightText: 2026 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of the functions for generating release notes"""

import importlib.util
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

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


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ("CI: Fix", "Fix"),
        ("CI(deps): Update", "Update"),
        ("CI(macOS): Fix", "macOS: Fix"),
        ("CI/docker : Fix", "docker: Fix"),
        ("CIFS: Fix", "CIFS: Fix"),
        ("tests: Fix CI: part", "tests: Fix CI: part"),
    ],
)
def test_shorten_prefix(notes, change, expected):
    """Check that only the general part of a prefix is removed"""
    assert notes.shorten_prefix(change, ["CI", "CI(deps)"]) == expected


def test_changes_without_general_prefixes_kept(notes):
    """Check that a category without general prefixes keeps its prefixes"""
    categories = [{"title": "macOS", "regexp": "macOS: "}]
    changes = ["macOS: Fix"]
    assert notes.split_to_categories(changes, categories) == {"macOS": changes}


def test_tool_manual_category(notes):
    """Keep manual changes separate from changes to the tool itself."""
    config = yaml.safe_load((UTILS / "release.yml").read_text(encoding="utf-8"))
    manual = "r.li manual: Update references"
    tool = "r.li: Fix output"
    assert notes.split_to_categories([manual, tool], config["notes"]["categories"]) == {
        "Documentation and Messages": [manual],
        "Tools": [tool],
    }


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


def test_support_section(notes, capsys):
    """Check the support section with a placeholder for sponsors"""
    notes.print_support()
    output = capsys.readouterr().out
    assert output.startswith("## Support GRASS\n")
    assert "Partner sponsors" in output
    assert "https://numfocus.org/donate-to-grass" in output
    assert "https://grass.osgeo.org/contribute/sponsoring/" in output
