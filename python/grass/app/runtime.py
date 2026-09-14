"""Provides functions for the main GRASS executable

SPDX-FileCopyrightText: 2024-2025 Vaclav Petras
SPDX-FileCopyrightText: GRASS Development Team
SPDX-License-Identifier: GPL-2.0-or-later

.. sectionauthor:: Vaclav Petras <wenzeslaus gmail com>

This is not a stable part of the API. Use at your own risk.
"""

import collections
import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import resource_paths

# Get the system name
WINDOWS = sys.platform.startswith("win")
CYGWIN = sys.platform.startswith("cygwin")
MACOS = sys.platform.startswith("darwin")


class RuntimePaths:
    """Get runtime paths to resources and basic GRASS build properties

    The resource paths are accessible as attributes (e.g., `.gisbase`, `.etc_dir`)
    and can optionally be exported to environment variables.

    Example:

    >>> paths = RuntimePaths(set_env_variables=True)
    >>> paths.etc_dir
    '/usr/lib/grass/etc'
    >>> os.environ["GRASS_ETCDIR"]
    '/usr/lib/grass/etc'
    """

    # Mapping of attribute names to environment variable name except the prefix.
    _env_vars = {
        "gisbase": "GISBASE",
        "colors_dir": "GRASS_COLORSDIR",
        "doc_dir": "GRASS_DOCDIR",
        "etc_dir": "GRASS_ETCDIR",
        "etcbin_dir": "GRASS_ETCBINDIR",
        "fonts_dir": "GRASS_FONTSDIR",
        "graphics_dir": "GRASS_GRAPHICSDIR",
        "guires_dir": "GRASS_GUIRESDIR",
        "guiscript_dir": "GRASS_GUISCRIPTDIR",
        "guiwx_dir": "GRASS_GUIWXDIR",
        "locale_dir": "GRASS_LOCALEDIR",
        "misc_dir": "GRASS_MISCDIR",
        "mkdocs_dir": "GRASS_MKDOCSDIR",
    }

    def __init__(self, *, env=None, set_env_variables=False, prefix=None):
        if env is None:
            env = os.environ
        self.env = env
        if prefix:
            self._custom_prefix = self._strip_gisbase(os.path.normpath(prefix))
        else:
            self._custom_prefix = None
        if set_env_variables:
            self.set_env_variables()

    @staticmethod
    def _strip_gisbase(prefix):
        """Return the installation prefix for a path which may be GISBASE

        GISBASE is the installation prefix with the GISBASE subdirectory
        appended, which is empty for some builds. The build writes the
        subdirectory with forward slashes even on Windows, so the components
        are compared rather than the strings, ignoring case where the
        file system does.
        """
        suffix = Path(resource_paths.GISBASE).parts
        parts = Path(prefix).parts
        if not suffix or len(parts) < len(suffix):
            return prefix
        tail = parts[len(parts) - len(suffix) :]
        if list(map(os.path.normcase, tail)) != list(map(os.path.normcase, suffix)):
            return prefix
        return str(Path(*parts[: len(parts) - len(suffix)]))

    def set_env_variables(self):
        """Populate all GRASS-related environment variables."""
        self.env["GRASS_PREFIX"] = self.prefix
        for env_var in self._env_vars.values():
            self.env[env_var] = self.__get_dir(env_var, use_env_values=False)

    @classmethod
    def env_variable_names(cls):
        """Return names of the environment variables holding the resource paths."""
        return list(cls._env_vars.values())

    @property
    def version(self):
        return resource_paths.GRASS_VERSION

    @property
    def version_major(self):
        return resource_paths.GRASS_VERSION_MAJOR

    @property
    def version_minor(self):
        return resource_paths.GRASS_VERSION_MINOR

    @property
    def ld_library_path_var(self):
        return resource_paths.LD_LIBRARY_PATH_VAR

    @property
    def grass_exe_name(self):
        return resource_paths.GRASS_EXE_NAME

    @property
    def grass_version_git(self):
        return resource_paths.GRASS_VERSION_GIT

    @property
    def grass_headers_version(self):
        return resource_paths.GRASS_HEADERS_VERSION

    @property
    def grass_headers_date(self):
        return resource_paths.GRASS_HEADERS_DATE

    @property
    def grass_arch(self):
        return resource_paths.GRASS_ARCH

    @property
    def config_projshare(self):
        return self.env.get("GRASS_PROJSHARE", resource_paths.CONFIG_PROJSHARE)

    @property
    def grass_cmake_config_dir(self):
        return (
            str(Path(self.prefix, resource_paths.GRASS_CMAKE_CONFIG))
            if self.is_cmake_build
            else ""
        )

    @property
    def grass_cmake_module_dir(self):
        return (
            str(Path(self.prefix, resource_paths.GRASS_CMAKE_MODULES))
            if self.is_cmake_build
            else ""
        )

    @property
    def grass_cmake_prefix_path(self):
        return resource_paths.GRASS_CMAKE_PREFIX_PATH

    @property
    def grass_cmake_c_compiler(self):
        return (
            str(Path(resource_paths.GRASS_CMAKE_C_COMPILER))
            if Path(resource_paths.GRASS_CMAKE_C_COMPILER).exists()
            and self.is_cmake_build
            else ""
        )

    @property
    def grass_cmake_cxx_compiler(self):
        return (
            str(Path(resource_paths.GRASS_CMAKE_CXX_COMPILER))
            if Path(resource_paths.GRASS_CMAKE_CXX_COMPILER).exists()
            and self.is_cmake_build
            else ""
        )

    @property
    def is_cmake_build(self):
        return resource_paths.GRASS_CMAKE_MODULES != ""

    @property
    def prefix(self):
        if self._custom_prefix:
            return self._custom_prefix
        return os.path.normpath(resource_paths.GRASS_PREFIX)

    def __getattr__(self, name):
        """Access paths by attributes."""
        if name in self._env_vars:
            env_var = self._env_vars[name]
            return self.__get_dir(env_var)
        msg = f"{type(self).__name__!r} has no attribute {name!r}"
        raise AttributeError(msg)

    def __dir__(self):
        """List both static and dynamic attributes."""
        base_dir = set(super().__dir__())
        dynamic_dir = set(self._env_vars.keys())
        return sorted(base_dir | dynamic_dir)

    def __get_dir(self, env_var, *, use_env_values=True):
        """Get the directory stored in the environmental variable 'env_var'

        If the environmental variable not yet set, it is retrieved and
        set from resource_paths."""
        if use_env_values and env_var in self.env and self.env[env_var]:
            return os.path.normpath(self.env[env_var])
        # Default to path from the installation
        path = getattr(resource_paths, env_var)
        return os.path.normpath(os.path.join(self.prefix, path))


def get_grass_config_dir(*, env):
    """Get configuration directory path

    Determines path of GRASS user configuration directory for the current platform
    using the build-time version information.
    """
    paths = RuntimePaths(env=env)
    return get_grass_config_dir_for_version(
        paths.version_major, paths.version_minor, env=env
    )


def get_grass_config_dir_for_version(major_version, minor_version, *, env):
    """Get configuration directory path for specific version

    Determines path of GRASS user configuration directory for the current platform
    and for the provided version.
    """
    if env.get("GRASS_CONFIG_DIR"):
        # use GRASS_CONFIG_DIR environmental variable is defined
        env_dirname = "GRASS_CONFIG_DIR"
    else:
        env_dirname = "APPDATA" if WINDOWS else "HOME"

    config_dir = env.get(env_dirname)
    if config_dir is None:
        msg = (
            f"The {env_dirname} variable is not set, ask your operating system support"
        )
        raise RuntimeError(msg)

    if not Path(config_dir).is_dir():
        msg = (
            f"The {env_dirname} variable points to directory which does"
            " not exist, ask your operating system support"
        )
        raise NotADirectoryError(msg)

    if WINDOWS:
        config_dirname = f"GRASS{major_version}"
    elif MACOS:
        config_dirname = os.path.join("Library", "GRASS", f"GRASS{major_version}")
    else:
        config_dirname = f".grass{major_version}"

    return os.path.join(config_dir, config_dirname)


def append_left_main_executable_paths(paths, install_path):
    """Add executables to PATH"""
    paths.appendleft(os.path.join(install_path, "bin"))
    if WINDOWS:
        # Standalone installer has dependencies which are on path in other cases.
        path = os.path.join(install_path, "extrabin")
        if Path(path).exists():
            paths.appendleft(path)

    # Without FHS, scripts are separated like in the source code.
    path = os.path.join(install_path, "scripts")
    if Path(path).exists():
        paths.appendleft(path)


def append_left_addon_paths(paths, config_dir, env):
    """Add addons to path"""
    # addons (base)
    addon_base = env.get("GRASS_ADDON_BASE")
    if not addon_base:
        name = (
            "addons"
            if not MACOS
            else f"Addons{resource_paths.GRASS_VERSION_MAJOR}.{resource_paths.GRASS_VERSION_MINOR}"
        )
        addon_base = os.path.join(config_dir, name)
        env["GRASS_ADDON_BASE"] = addon_base

    # Adding the paths is platform-dependent, but we add them regardless of their
    # existence, because they might be created later after the setup is done
    # when installing addons.
    if not WINDOWS:
        script_path = os.path.join(addon_base, "scripts")
        paths.appendleft(script_path)
    paths.appendleft(os.path.join(addon_base, "bin"))

    # addons (path)
    addon_path = env.get("GRASS_ADDON_PATH")
    if addon_path:
        for path in addon_path.split(os.pathsep):
            paths.appendleft(path)


def set_executable_paths(install_path, grass_config_dir, env):
    """Add paths with executables to PATH in _env_

    Paths already present are not added again, so calling this repeatedly on
    the same environment does not grow the variable. Paths from another
    installation are still added in front of the existing ones.
    """
    paths = collections.deque()
    # Addons
    append_left_addon_paths(paths, grass_config_dir, env=env)
    # Standard installation
    append_left_main_executable_paths(paths, install_path=install_path)

    existing = env.get("PATH") or ""
    present = existing.split(os.pathsep) if existing else []
    paths = [path for path in paths if path not in present]
    if not paths:
        return
    if existing:
        paths.append(existing)
    env["PATH"] = os.pathsep.join(paths)


def set_paths(install_path, grass_config_dir):
    """Set variables with executable paths, library paths, and other paths"""
    set_executable_paths(
        install_path=install_path, grass_config_dir=grass_config_dir, env=os.environ
    )
    # Set LD_LIBRARY_PATH (etc) to find GRASS shared libraries.
    # This works for subprocesses, but won't affect the current process.
    set_dynamic_library_path(
        variable_name=resource_paths.LD_LIBRARY_PATH_VAR,
        install_path=install_path,
        env=os.environ,
    )
    set_python_path_variable(install_path=install_path, env=os.environ)

    # retrieving second time, but now it is always set
    addon_base = os.getenv("GRASS_ADDON_BASE")
    set_man_path(install_path=install_path, addon_base=addon_base, env=os.environ)
    set_isis()
    set_proj_data_for_conda(install_path=install_path, env=os.environ)


def _find_conda_prefix(install_path):
    """Return the prefix of the conda environment GRASS is installed in, or None"""
    install_path = Path(install_path).resolve()
    for path in (install_path, *install_path.parents):
        if (path / "conda-meta").is_dir():
            return path
    return None


def set_proj_data_for_conda(install_path, env):
    """Set PROJ_DATA as activation of the conda environment would

    Without that activation, PROJ may not find its database (proj.db) in a
    conda environment. This sets PROJ_DATA to the PROJ directory of the conda
    environment GRASS is installed in. Nothing is changed when PROJ_DATA or
    PROJ_LIB is set, when GRASS is not in a conda environment, or when the
    directory has no proj.db.

    Like activation of the conda environment, this affects all PROJ users in
    the process when *env* is os.environ.

    :param install_path: GRASS installation path (GISBASE)
    :param env: environment to modify (e.g., os.environ)
    """
    if env.get("PROJ_DATA") or env.get("PROJ_LIB"):
        return
    prefix = _find_conda_prefix(install_path)
    if not prefix:
        return
    # Directories used by the activation script of the proj conda package
    # (Unix, then Windows layout)
    for proj_data in (prefix / "share" / "proj", prefix / "Library" / "share" / "proj"):
        if (proj_data / "proj.db").is_file():
            env["PROJ_DATA"] = os.fspath(proj_data)
            return


def set_man_path(install_path, addon_base, env):
    """Set path for the GRASS man pages"""
    grass_man_path = os.path.join(install_path, "docs", "man")
    addons_man_path = os.path.join(addon_base, "docs", "man")
    man_path = env.get("MANPATH")
    paths = collections.deque()
    if man_path:
        paths.appendleft(man_path)
    else:
        system_path = None
        if manpath_executable := shutil.which("manpath"):
            try:
                system_path = subprocess.run(
                    [manpath_executable],
                    text=True,
                    check=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    timeout=2,
                ).stdout.strip()
            except (OSError, subprocess.SubprocessError):
                pass

        if system_path:
            # Variable does not exist, but the system has the information.
            paths.appendleft(system_path)
    paths.appendleft(addons_man_path)
    paths.appendleft(grass_man_path)
    os.environ["MANPATH"] = os.pathsep.join(paths)


def set_dynamic_library_path(variable_name, install_path, env):
    """Define path to dynamic libraries (LD_LIBRARY_PATH on Linux)

    The path is not added again if it is already there, so calling this
    repeatedly on the same environment does not grow the variable.
    """
    library_path = os.path.join(install_path, "lib")
    existing = env.get(variable_name) or ""
    if library_path in existing.split(os.pathsep):
        return
    env[variable_name] = (
        (existing + os.pathsep + library_path) if existing else library_path
    )


def set_python_path_variable(install_path, env):
    """Set PYTHONPATH to find GRASS Python package in subprocesses"""
    path = env.get("PYTHONPATH")
    etcpy = os.path.join(install_path, "etc", "python")
    if path and etcpy in path.split(os.pathsep):
        return
    path = etcpy + os.pathsep + path if path else etcpy
    env["PYTHONPATH"] = path


def set_path_to_python_executable(env):
    """Set GRASS_PYTHON environment variable"""
    if not env.get("GRASS_PYTHON"):
        env["GRASS_PYTHON"] = sys.executable


def set_defaults(config_projshare_path):
    """Set paths or commands for dependencies and auxiliary utilities"""
    # GRASS_PAGER
    if not os.getenv("GRASS_PAGER"):
        if shutil.which("more"):
            pager = "more"
        elif shutil.which("less"):
            pager = "less"
        elif WINDOWS:
            pager = "more"
        else:
            pager = "cat"
        os.environ["GRASS_PAGER"] = pager

    # GRASS_PYTHON
    set_path_to_python_executable(env=os.environ)

    # GRASS_GNUPLOT
    if not os.getenv("GRASS_GNUPLOT"):
        os.environ["GRASS_GNUPLOT"] = "gnuplot -persist"

    # GRASS_PROJSHARE
    if not os.getenv("GRASS_PROJSHARE") and config_projshare_path:
        os.environ["GRASS_PROJSHARE"] = config_projshare_path


def set_display_defaults():
    """Predefine monitor size for certain architectures"""
    if os.getenv("HOSTTYPE") == "arm":
        # small monitor on ARM (iPAQ, zaurus... etc)
        os.environ["GRASS_RENDER_HEIGHT"] = "320"
        os.environ["GRASS_RENDER_WIDTH"] = "240"


def set_browser(install_path):
    """Set path to HTML browser"""
    # GRASS_HTML_BROWSER
    browser = os.getenv("GRASS_HTML_BROWSER")
    if not browser:
        if MACOS:
            # OSX doesn't execute browsers from the shell PATH - route through a script
            browser = os.path.join(install_path, "etc", "html_browser_mac.sh")
            os.environ["GRASS_HTML_BROWSER_MACOSX"] = "-b com.apple.helpviewer"

        if WINDOWS:
            browser = "start"
        elif CYGWIN:
            browser = "explorer"
        else:
            # the usual suspects
            browsers = [
                "xdg-open",
                "x-www-browser",
                "htmlview",
                "konqueror",
                "mozilla",
                "mozilla-firefox",
                "firefox",
                "iceweasel",
                "opera",
                "google-chrome",
                "chromium",
                "netscape",
                "dillo",
                "lynx",
                "links",
                "w3c",
            ]
            for candidate in browsers:
                if shutil.which(candidate):
                    browser = candidate
                    break

    elif MACOS:
        # OSX doesn't execute browsers from the shell PATH - route through a script
        os.environ["GRASS_HTML_BROWSER_MACOSX"] = "-b %s" % browser
        browser = os.path.join(install_path, "etc", "html_browser_mac.sh")

    if not browser:
        # even so we set to 'xdg-open' as a generic fallback
        browser = "xdg-open"

    os.environ["GRASS_HTML_BROWSER"] = browser


def set_isis():
    """Enable a mixed ISIS-GRASS environment

    ISIS is Integrated Software for Imagers and Spectrometers by USGS.
    """
    if os.getenv("ISISROOT"):
        isis = os.getenv("ISISROOT")
        os.environ["ISIS_LIB"] = isis + os.sep + "lib"
        os.environ["ISIS_3RDPARTY"] = isis + os.sep + "3rdParty" + os.sep + "lib"
        os.environ["QT_PLUGIN_PATH"] = isis + os.sep + "3rdParty" + os.sep + "plugins"
        # os.environ['ISIS3DATA'] = isis + "$ISIS3DATA"
        libpath = os.getenv("LD_LIBRARY_PATH", "")
        isislibpath = os.getenv("ISIS_LIB")
        isis3rdparty = os.getenv("ISIS_3RDPARTY")
        os.environ["LD_LIBRARY_PATH"] = (
            libpath + os.pathsep + isislibpath + os.pathsep + isis3rdparty
        )


def ensure_home():
    """Set HOME if not set on MS Windows"""
    if WINDOWS and not os.getenv("HOME"):
        os.environ["HOME"] = os.path.join(os.getenv("HOMEDRIVE"), os.getenv("HOMEPATH"))
