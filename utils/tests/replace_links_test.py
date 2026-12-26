# SPDX-FileCopyrightText: 2026 Vaclav Petras
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests for the link replacement in a built site by replace_links.py."""

import importlib
import sys
from pathlib import Path

import pytest

UTILS_DIR = Path(__file__).resolve().parent.parent

BASE = "https://grass.osgeo.org/grass-stable/manuals/"
SOCIAL_BASE = "https://grass.osgeo.org/grass-devel/manuals/"


@pytest.fixture(scope="module")
def replace_links():
    """Import replace_links from utils and clean up afterwards"""
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(UTILS_DIR))
        yield importlib.import_module("replace_links")
        sys.modules.pop("replace_links", None)


@pytest.mark.parametrize(
    ("url", "page_dir", "expected"),
    [
        (f"{BASE}r.info.html", ".", "r.info.html"),
        (f"{BASE}addons/r.manning.html", ".", "addons/r.manning.html"),
        (f"{BASE}r.watershed.html", "addons", "../r.watershed.html"),
        (f"{BASE}addons/r.manning.html", "addons", "r.manning.html"),
        (f"{BASE}r.info.html", "libpython/_modules", "../../r.info.html"),
        (f"{BASE}r.info.html#examples", "addons", "../r.info.html#examples"),
        (f"{BASE}addons/", ".", "addons/"),
        (BASE, "addons", "../"),
        (BASE, ".", "./"),
    ],
)
def test_relative_url(replace_links, url, page_dir, expected):
    assert replace_links.relative_url(url, BASE, page_dir) == expected


@pytest.mark.parametrize(
    "url",
    [
        "https://grass.osgeo.org/grass-devel/manuals/r.info.html",
        "https://grass.osgeo.org/grass-stable/manualsx/r.info.html",
        "https://example.org/grass-stable/manuals/r.info.html",
        "r.info.html",
        "#examples",
    ],
)
def test_other_urls_unchanged(replace_links, url):
    assert replace_links.relative_url(url, BASE, "addons") == url


def test_links_in_tags(replace_links):
    html = (
        f'<p>See <a href="{BASE}r.info.html">r.info</a> and '
        f"<img alt='logo' src='{BASE}grass_logo.svg'>.</p>"
    )
    expected = (
        '<p>See <a href="../r.info.html">r.info</a> and '
        "<img alt='logo' src='../grass_logo.svg'>.</p>"
    )
    assert (
        replace_links.replace_links_in_html(html, BASE, "addons", SOCIAL_BASE)
        == expected
    )


@pytest.mark.parametrize(
    "html",
    [
        f"<p>Published at {BASE}r.info.html</p>",
        f'<link rel="canonical" href="{BASE}r.info.html">',
        f'<link href="{BASE}r.info.html" rel="canonical">',
        f"<link rel=canonical href={BASE}r.info.html>",
        f'<meta property="og:description" content="{BASE}">',
    ],
)
def test_unchanged(replace_links, html):
    assert replace_links.replace_links_in_html(html, BASE, ".", SOCIAL_BASE) == html


@pytest.mark.parametrize("name", ["og:image", "og:url", "twitter:image"])
def test_social_tags(replace_links, name):
    html = f'<meta property="{name}" content="{BASE}assets/r.info.png" />'
    expected = f'<meta property="{name}" content="{SOCIAL_BASE}assets/r.info.png" />'
    assert replace_links.replace_links_in_html(html, BASE, ".", SOCIAL_BASE) == expected


def test_site(replace_links, tmp_path):
    """Only HTML files are changed, so the sitemap keeps the stable URLs."""
    (tmp_path / "addons").mkdir()
    (tmp_path / "index.html").write_text(f'<a href="{BASE}addons/">Addons</a>')
    (tmp_path / "addons" / "r.manning.html").write_text(
        f'<a href="{BASE}r.sim.water.html">r.sim.water</a>'
    )
    (tmp_path / "r.info.html").write_text('<a href="r.slope.aspect.html">x</a>')
    sitemap = f"<urlset><url><loc>{BASE}r.info.html</loc></url></urlset>"
    (tmp_path / "sitemap.xml").write_text(sitemap)

    assert replace_links.replace_links_in_site(tmp_path, BASE, SOCIAL_BASE) == 2
    assert (tmp_path / "index.html").read_text() == '<a href="addons/">Addons</a>'
    assert (tmp_path / "addons" / "r.manning.html").read_text() == (
        '<a href="../r.sim.water.html">r.sim.water</a>'
    )
    assert (tmp_path / "sitemap.xml").read_text() == sitemap
