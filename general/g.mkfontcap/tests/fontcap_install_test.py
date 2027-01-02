# Copyright (C) 2026 by the GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests for the CMake fontcap installation script."""

import os
from pathlib import Path
import shutil
import stat
import subprocess

import pytest

pytestmark = pytest.mark.skipif(not shutil.which("cmake"), reason="CMake is required")


def install_fontcap(
    tmp_path, *, absolute_fonts=False, absolute_etc=False, env=None, umask=-1
):
    """Run the install script with an isolated font list and installation."""
    prefix = tmp_path / "install prefix"
    fonts = tmp_path / "shared fonts" if absolute_fonts else Path("share/grass/fonts")
    etc = tmp_path / "shared etc" if absolute_etc else Path("share/grass/etc")
    outdir = tmp_path / "build output"
    build_font_path = f"{outdir.as_posix()}/{fonts.as_posix()}/romans.hmp"
    if os.name == "nt":
        build_font_path = build_font_path.replace("/", "\\")
    original = (
        f"romans|Roman simplex|0|{build_font_path}|0|utf-8|\n"
        "external|External font|1|/external/font.ttf|0|utf-8|\n"
    )
    fontcap = tmp_path / "fontcap"
    fontcap.write_text(original, encoding="utf-8")
    template = Path(__file__).resolve().parents[1] / "install_fontcap.cmake.in"
    generated = tmp_path / "install_fontcap.cmake"
    script = tmp_path / "install.cmake"
    script.write_text(
        'configure_file("${TEMPLATE}" "${GENERATED}" @ONLY)\n'
        'file(INSTALL "${fontcap_file}" DESTINATION "${DESTINATION}")\n'
        'include("${GENERATED}")\n',
        encoding="utf-8",
    )
    process_env = os.environ.copy()
    process_env.pop("DESTDIR", None)
    process_env.pop("CMAKE_INSTALL_MODE", None)
    process_env.update(env or {})
    subprocess.run(
        [
            "cmake",
            f"-DTEMPLATE={template.as_posix()}",
            f"-DGENERATED={generated.as_posix()}",
            f"-Dfontcap_file={fontcap.as_posix()}",
            f"-DOUTDIR={outdir.as_posix()}",
            f"-DGRASS_INSTALL_FONTSDIR={fonts.as_posix()}",
            f"-DGRASS_INSTALL_ETCDIR={etc.as_posix()}",
            f"-DCMAKE_INSTALL_PREFIX={prefix.as_posix()}",
            f"-DDESTINATION={(prefix / etc).as_posix()}",
            "-P",
            str(script),
        ],
        check=True,
        capture_output=True,
        env=process_env,
        umask=umask,
    )
    assert fontcap.read_text(encoding="utf-8") == original
    installed = Path(process_env.get("DESTDIR", "") + str(prefix / etc)) / "fontcap"
    entries = installed.read_text(encoding="utf-8").splitlines()
    assert entries[0].split("|")[3] == str(prefix / fonts / "romans.hmp")
    assert entries[1] == "external|External font|1|/external/font.ttf|0|utf-8|"
    return installed


@pytest.mark.parametrize("absolute_fonts", [False, True])
@pytest.mark.parametrize("absolute_etc", [False, True])
def test_install_directories(tmp_path, absolute_fonts, absolute_etc):
    """Honor both relative and absolute installation directories."""
    install_fontcap(tmp_path, absolute_fonts=absolute_fonts, absolute_etc=absolute_etc)


@pytest.mark.skipif(os.name == "nt", reason="DESTDIR is a Unix packaging mechanism")
@pytest.mark.parametrize("absolute_fonts", [False, True])
@pytest.mark.parametrize("absolute_etc", [False, True])
def test_staged_install(tmp_path, absolute_fonts, absolute_etc):
    """The staging directory must not be included in installed font paths."""
    install_fontcap(
        tmp_path,
        absolute_fonts=absolute_fonts,
        absolute_etc=absolute_etc,
        env={"DESTDIR": str(tmp_path / "stage")},
    )


@pytest.mark.skipif(os.name == "nt", reason="POSIX permissions and umask")
def test_symlink_install_permissions(tmp_path):
    """The generated font list remains readable by every installed user."""
    installed = install_fontcap(
        tmp_path, env={"CMAKE_INSTALL_MODE": "SYMLINK"}, umask=0o077
    )
    assert not installed.is_symlink()
    assert stat.S_IMODE(installed.stat().st_mode) == 0o644
