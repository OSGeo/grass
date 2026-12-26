#!/usr/bin/env bash
#
# Builds, installs and packages GRASS with the script which builds the OSGeo4W
# package, then adds what only the tests need. The files which the package
# installs are not changed.
#
# Usage: build_osgeo4w.sh [path]
#
# path	Directory with the source code (default: the current directory)
#
# GRASS_POSTFIX must be set to the major and minor version without a separator,
# as the package has them in the names of its directory and launchers.

set -e

test -d "$1" && cd "$1"

export OSGEO4W_ROOT_MSYS=/c/OSGeo4W

# The packaging creates import libraries with the MSVC tools, which it finds
# through VCPATH.
vswhere="/c/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe"
vs_path=$("$vswhere" -latest -products '*' \
    -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 \
    -property installationPath | tr -d '\r')
vs_path=$(cygpath -u "$vs_path")
vc_version=$(tr -d '[:space:]' \
    <"${vs_path}/VC/Auxiliary/Build/Microsoft.VCToolsVersion.default.txt")
export VCPATH="${vs_path}/VC/Tools/MSVC/${vc_version}/bin/HostX64/x64"
# The tools are needed only after the compilation, so check them now.
if ! [ -x "${VCPATH}/dumpbin.exe" ]; then
    echo "dumpbin.exe not found in ${VCPATH}" >&2
    exit 1
fi

bash mswindows/osgeo4w/package.sh

gisbase=${OSGEO4W_ROOT_MSYS}/apps/grass/grass${GRASS_POSTFIX}
test_dir=${OSGEO4W_ROOT_MSYS}/opt/grass
bash_bin=${test_dir}/bash_bin

mkdir -p "$bash_bin"

# Tests written as shell scripts call the Python tools without the extension.
for script in "${gisbase}"/scripts/*.py; do
    tool="${bash_bin}/$(basename "$script" .py)"
    cp "$script" "$tool"
    chmod ugo+x "$tool"
done

# Tests call grass without the version in the name, while the launcher in
# the package has it.
cat >"${test_dir}/grass.bat" <<EOT
@call "$(cygpath -w "${OSGEO4W_ROOT_MSYS}/bin/grass${GRASS_POSTFIX}.bat")" %*
EOT

# The launcher resets PATH with o4w_env.bat, which then calls the scripts in
# etc/ini. This one adds sh and other tools from MSYS2 for the tests written
# as shell scripts, the tools without the extension, and the launcher
# created above. MSYS2 goes after OSGeo4W, but before the Windows directories,
# which have different programs under the same names (find, sort).
cat >"${OSGEO4W_ROOT_MSYS}/etc/ini/grass_tests.bat" <<EOT
set PATH=$(cygpath -w "${OSGEO4W_ROOT_MSYS}/bin");$(cygpath -w /usr/bin);%PATH%;$(cygpath -w "${bash_bin}");$(cygpath -w "${test_dir}")
EOT

# The launcher is a batch file, so the steps which run in the MSYS2 shell
# use the startup script directly and the profile sets what it needs there.
cp "${gisbase}/etc/grass${GRASS_POSTFIX}.py" "${bash_bin}/grass"
chmod ugo+x "${bash_bin}/grass"
cat >"${HOME}/.bash_profile" <<EOT
export PATH="${OSGEO4W_ROOT_MSYS}/bin:/usr/bin:${gisbase}/bin:${bash_bin}"
export PYTHONHOME="${OSGEO4W_ROOT_MSYS}/apps/Python312"
export PYTHONPATH="${gisbase}/etc/python"
export PYTHONUTF8=1
EOT
