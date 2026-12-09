#!/usr/bin/env python3

# SPDX-FileCopyrightText: 2025-2026 Vaclav Petras
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Replace absolute links to the published manual in a built documentation site.

Sources link to other parts of the manual, such as tools, addons, and the
Python API, using absolute URLs of the stable manual. In a site built from
one version, these links lead to pages of another version. This script
rewrites links in a and img tags which start with the base URL to links
relative to each page, so that they stay within the built site. Other tags,
such as canonical links, are not changed.

Social preview tags must contain absolute URLs, so in them the base URL
is replaced by another absolute URL.

Usage:

    python utils/replace_links.py site/ \\
        --base-url https://grass.osgeo.org/grass-stable/manuals/ \\
        --social-base-url https://grass.osgeo.org/grass-devel/manuals/
"""

import argparse
import posixpath
import re
from pathlib import Path

# A start tag. Attribute values may contain the > character. Text in scripts
# which looks like a tag is matched too.
TAG_PATTERN = re.compile(r"""<[a-zA-Z](?:[^>"']|"[^"]*"|'[^']*')*>""")
LINK_TAG_PATTERN = re.compile(r"<(?:a|img)\s", re.IGNORECASE)
LINK_ATTRIBUTE_PATTERN = re.compile(r"""(\s(?:href|src)=(["']))(.*?)(\2)""")
SOCIAL_TAG_PATTERN = re.compile(
    r"""<meta\s[^>]*\bproperty=["'](?:og:image|og:url|twitter:image)["']"""
)
CONTENT_ATTRIBUTE_PATTERN = re.compile(r"""(\scontent=(["']))(.*?)(\2)""")


def relative_url(url, base_url, page_dir):
    """Return url relative to page_dir if it starts with base_url.

    The page_dir is the directory of the page within the site
    as a POSIX path, with "." for the root of the site.
    Other URLs are returned unchanged.
    """
    if not url.startswith(base_url):
        return url
    # The query and fragment, if any, are kept as they are.
    path, suffix = re.fullmatch(r"([^?#]*)(.*)", url[len(base_url) :]).groups()
    relative = posixpath.relpath(path or ".", page_dir)
    if not path or path.endswith("/"):
        relative = "./" if relative == "." else f"{relative}/"
    return f"{relative}{suffix}"


def replace_attribute_values(pattern, function, tag):
    """Replace values of attributes matched by pattern using function."""
    return pattern.sub(lambda match: f"{match[1]}{function(match[3])}{match[4]}", tag)


def replace_in_tag(tag, base_url, page_dir, social_base_url):
    """Replace links in one start tag."""
    if SOCIAL_TAG_PATTERN.match(tag):
        return replace_attribute_values(
            CONTENT_ATTRIBUTE_PATTERN,
            lambda url: (
                social_base_url + url.removeprefix(base_url)
                if url.startswith(base_url)
                else url
            ),
            tag,
        )
    if LINK_TAG_PATTERN.match(tag):
        return replace_attribute_values(
            LINK_ATTRIBUTE_PATTERN,
            lambda url: relative_url(url, base_url, page_dir),
            tag,
        )
    return tag


def replace_links_in_html(text, base_url, page_dir, social_base_url):
    """Replace links in the HTML text of a page in page_dir."""
    return TAG_PATTERN.sub(
        lambda match: replace_in_tag(match[0], base_url, page_dir, social_base_url),
        text,
    )


def replace_links_in_site(site_dir, base_url, social_base_url):
    """Replace links in all HTML files of a site.

    Returns the number of changed files.
    """
    site_dir = Path(site_dir)
    changed = 0
    for path in site_dir.rglob("*.html"):
        page_dir = path.parent.relative_to(site_dir).as_posix()
        text = path.read_text(encoding="utf-8")
        new_text = replace_links_in_html(text, base_url, page_dir, social_base_url)
        if new_text != text:
            path.write_text(new_text, encoding="utf-8")
            changed += 1
    return changed


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Make links to the published manual relative in a built site "
            "and point social preview tags to another URL"
        )
    )
    parser.add_argument("site_dir", help="Directory with the built HTML site")
    parser.add_argument(
        "--base-url",
        required=True,
        help="URL of the manual, ending with a slash, whose links are made relative",
    )
    parser.add_argument(
        "--social-base-url",
        required=True,
        help="URL, ending with a slash, replacing the base URL in social tags",
    )
    args = parser.parse_args()
    for url in (args.base_url, args.social_base_url):
        if not url.endswith("/"):
            parser.error(f"URL must end with a slash: {url}")

    changed = replace_links_in_site(args.site_dir, args.base_url, args.social_base_url)
    print(f"Replaced links in {changed} files")


if __name__ == "__main__":
    main()
