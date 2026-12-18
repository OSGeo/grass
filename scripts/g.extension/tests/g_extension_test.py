"""Test g.extension"""

import sys

import pytest

import grass.script as gs


# This should cover both C and Python tools.
@pytest.mark.parametrize("name", ["r.stream.distance", "r.lake.series"])
def test_install(session, tools, name):
    """Test that a tools installs and gives help message"""
    version = tools.g_version(flags="g").keyval["version"]
    if sys.platform.startswith("win") and not version.endswith(".0dev"):
        # Precompiled addons for Windows are published only for main and for
        # releases, and for a release only after its tag is built.
        pytest.skip(f"No precompiled addons on Windows for version {version}")
    tools.g_extension(extension=name)
    assert tools.call_cmd([name, "--help"]).stderr
    # Check that the installed extension is in the get_commands() list
    # i.e., GRASS_ADDON_BASE is accessible or not.
    commands = gs.get_commands(env=session.env)[0]
    assert name in commands, f"Extension {name} not found in get_commands() list"


TOOL_SOURCE = """\
#!/usr/bin/env python3

# %module
# % description: Tests installation of a tool documented only in Markdown.
# % keyword: general
# %end

import grass.script as gs


def main():
    gs.parser()


if __name__ == "__main__":
    main()
"""

MAKEFILE = """\
MODULE_TOPDIR = ../..

PGM = {name}

include $(MODULE_TOPDIR)/include/Make/Script.make

default: script
"""

CMAKELISTS = """\
cmake_minimum_required(VERSION 3.22)

project({name})

include(build_addon)

build_addon(${{PROJECT_NAME}} SOURCES {name}.py DOCFILES {name}.md)
"""


@pytest.mark.skipif(sys.platform.startswith("win"), reason="Temporarily disable tests.")
def test_install_markdown_only(tools, tmp_path):
    """Test that a tool without the legacy HTML page installs"""
    name = "g.test.mdonly"
    source = tmp_path / name
    source.mkdir()
    (source / f"{name}.py").write_text(TOOL_SOURCE)
    (source / f"{name}.md").write_text("## DESCRIPTION\n\nThis is a test tool.\n")
    (source / "Makefile").write_text(MAKEFILE.format(name=name))
    (source / "CMakeLists.txt").write_text(CMAKELISTS.format(name=name))
    prefix = tmp_path / "addons"

    tools.g_extension(extension=name, url=str(source), prefix=str(prefix))

    assert (prefix / "scripts" / name).exists()
    assert (prefix / "docs" / "mkdocs" / "source" / f"{name}.md").exists()
    assert (prefix / "docs" / "man" / "man1" / f"{name}.1").exists()
    assert not (prefix / "docs" / "html" / f"{name}.html").exists()
