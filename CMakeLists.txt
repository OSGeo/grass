################################################################################
#
# AUTHOR(S):    Rashad Kanavath, Huidae Cho and Nicklas Larsson (main authors)
#
# PURPOSE:      CMakeLists.txt root that adds options to activate/deactivate
#               3rd party libraries
#
# SPDX-FileCopyrightText: 2020-2025 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later
#
################################################################################

cmake_minimum_required(VERSION 3.22)
set(CMAKE_DISABLE_IN_SOURCE_BUILD ON)

#[[
if(DEFINED ENV{VCPKG_DEFAULT_TRIPLET} AND NOT DEFINED VCPKG_TARGET_TRIPLET)
set(VCPKG_TARGET_TRIPLET "$ENV{VCPKG_DEFAULT_TRIPLET}" CACHE STRING "")
endif()
]]
list(
    PREPEND CMAKE_MODULE_PATH
    "${CMAKE_SOURCE_DIR}/cmake/find_scripts"
    "${CMAKE_SOURCE_DIR}/cmake/modules"
)

include(get_versions)
get_versions(
    "include/VERSION"
    GRASS_VERSION_MAJOR
    GRASS_VERSION_MINOR
    GRASS_VERSION_RELEASE
    GRASS_VERSION_SUFFIX
    GRASS_VERSION_DATE
)

set(GRASS_VERSION_NUMBER
    ${GRASS_VERSION_MAJOR}.${GRASS_VERSION_MINOR}.${GRASS_VERSION_RELEASE}${GRASS_VERSION_SUFFIX}
)
set(GRASS_VERSION_STRING
    ${GRASS_VERSION_MAJOR}.${GRASS_VERSION_MINOR}.${GRASS_VERSION_RELEASE}
)
message(STATUS "GRASS_VERSION_NUMBER  =  '${GRASS_VERSION_NUMBER}'")
set(GRASS_VERSION_UPDATE_PKG "0.2")

project(
    GRASS
    VERSION ${GRASS_VERSION_STRING}
    HOMEPAGE_URL https://grass.osgeo.org
)
string(TOLOWER ${PROJECT_NAME} PROJECT_NAME_LOWER)

set(BUILD_SHARED_LIBS ON)
# message(FATAL_ERROR "VCPKG_TARGET_TRIPLET=${VCPKG_TARGET_TRIPLET}")
if(MSVC)
    if(BUILD_SHARED_LIBS)
        set(CMAKE_WINDOWS_EXPORT_ALL_SYMBOLS TRUE)
    endif()
    set_property(GLOBAL PROPERTY USE_FOLDERS ON)
endif()

if(NOT CMAKE_CXX_STANDARD)
    set(CMAKE_CXX_STANDARD 17)
    set(CMAKE_CXX_STANDARD_REQUIRED ON)
endif()

if(NOT CMAKE_C_STANDARD)
    set(CMAKE_C_STANDARD 11)
    set(CMAKE_C_STANDARD_REQUIRED ON)
endif()

set(x11_default_option_enabled ON)
set(nls_default_option_enabled ON)
if(WIN32)
    set(x11_default_option_enabled OFF)
    set(nls_default_option_enabled OFF)
elseif(APPLE)
    set(x11_default_option_enabled OFF)
endif()
set(lfs_default_option_enabled ON)

# Opt-in ccache, unless the user already chose a compiler launcher.
if(NOT MSVC)
    option(USE_CCACHE "Use ccache to cache compiler output" OFF)
    if(USE_CCACHE)
        find_program(CCACHE_PROGRAM ccache)
        if(CCACHE_PROGRAM)
            foreach(lang C CXX)
                if(NOT CMAKE_${lang}_COMPILER_LAUNCHER)
                    set(CMAKE_${lang}_COMPILER_LAUNCHER "${CCACHE_PROGRAM}")
                endif()
                message(
                    STATUS
                    "${lang} compiler launcher: ${CMAKE_${lang}_COMPILER_LAUNCHER}"
                )
            endforeach()
        else()
            message(WARNING "USE_CCACHE is ON, but ccache was not found")
        endif()
    endif()
endif()

if(CMAKE_BUILD_TYPE)
    set(grass_build_type "${CMAKE_BUILD_TYPE}")
    if(MSVC)
        set(find_library_suffix "")
    else()
        string(TOLOWER "${grass_build_type}" grass_build_type_lc)
        set(find_library_suffix "_RELEASE")
        if(grass_build_type_lc STREQUAL "debug")
            set(find_library_suffix "_DEBUG")
        endif()
    endif()
else()
    set(find_library_suffix "")
    if(MSVC)
        set(CMAKE_BUILD_TYPE "DEBUG")
    endif()
endif()

# For install tree (first do install tree)
set(LD_LIBRARY_PATH_VAR "LD_LIBRARY_PATH")
if(APPLE)
    set(LD_LIBRARY_PATH_VAR "LD_RUN_PATH")
elseif(WIN32)
    set(LD_LIBRARY_PATH_VAR "PATH")
endif()

# Graphics options
option(WITH_X11 "Build with X11 support" ${x11_default_option_enabled})
option(WITH_OPENGL "Build with OpenGL support" ON)
option(WITH_CAIRO "Build with Cairo support" ON)
option(WITH_LIBPNG "Build with libpng support ." ON)

# Data storage options
option(WITH_SQLITE "Build with SQLite support" ON)
option(WITH_POSTGRES "Build with Postgres support" ON)
option(WITH_MYSQL "Build with MySQL support" OFF)
option(WITH_ODBC "Build with ODBC support" OFF)
option(WITH_ZSTD "Build with zstd support" ON)
option(WITH_BZLIB "Build with bzlib support" OFF)

# Command-line options
option(WITH_READLINE "Build with Readline support" OFF)

# Language options
option(WITH_FREETYPE "Build with FreeType support" ON)
option(WITH_NLS "Build with NLS support" ${nls_default_option_enabled})

# Computing options
option(WITH_FFTW "Build with FFTW support" ON)
option(WITH_CBLAS "Build with CBLAS support" ON)
option(WITH_LAPACKE "Build with LAPACKE support" ON)
option(WITH_OPENMP "Build with OpenMP support" ON)
option(WITH_LIBSVM "Build with LIBSVM support" OFF)

# Data format options
option(WITH_TIFF "Build with LibTIFF support ." ON)
option(WITH_NETCDF "Build with NetCDF support" OFF)
option(WITH_GEOS "Build with GEOS support" ON)
option(WITH_PDAL "Build with PDAL support" ON)
option(WITH_LIBLAS "Build with libLAS support" OFF)

# Other options
option(
    WITH_LARGEFILES
    "Build with large file support"
    ${lfs_default_option_enabled}
)
option(WITH_DOCS "Build documentation" ON)
option(
    WITH_DOCS_SITE
    "Build the documentation site if zensical is available"
    ON
)
option(WITH_GUI "Build GUI" ON)
option(WITH_FHS "Install with FHS" OFF)

include(check_target)
include(CheckDependentLibraries)

# Set target architecture, as displayed by e.g. `g.version -g` or `grass --config arch`
string(TOLOWER "${CMAKE_SYSTEM_PROCESSOR}" BUILD_CPU)
string(TOLOWER "${CMAKE_SYSTEM_NAME}" BUILD_OS)
set(BUILD_ARCH "${BUILD_CPU}-${BUILD_OS}")
if(CMAKE_SYSTEM_VERSION)
    set(BUILD_ARCH "${BUILD_ARCH}${CMAKE_SYSTEM_VERSION}")
endif()

# Setup GRASS install directories
include(GRASSInstallDirs)

# Setup build locations.
if(MSVC)
    set(CMAKE_LIBRARY_OUTPUT_DIRECTORY_${CMAKE_BUILD_TYPE}
        ${OUTDIR}/${GRASS_INSTALL_LIBDIR}
    )
elseif(NOT CMAKE_LIBRARY_OUTPUT_DIRECTORY)
    set(CMAKE_LIBRARY_OUTPUT_DIRECTORY ${OUTDIR}/${GRASS_INSTALL_LIBDIR})
endif()
if(MSVC)
    set(CMAKE_ARCHIVE_OUTPUT_DIRECTORY_${CMAKE_BUILD_TYPE}
        ${OUTDIR}/${GRASS_INSTALL_LIBDIR}
    )
elseif(NOT CMAKE_ARCHIVE_OUTPUT_DIRECTORY)
    set(CMAKE_ARCHIVE_OUTPUT_DIRECTORY ${OUTDIR}/${GRASS_INSTALL_LIBDIR})
endif()

if(APPLE)
    set(CMAKE_MACOSX_RPATH TRUE)
endif()

set(CMAKE_INSTALL_RPATH "${CMAKE_INSTALL_PREFIX}/${GRASS_INSTALL_LIBDIR}")
set(CMAKE_INSTALL_RPATH_USE_LINK_PATH TRUE)

# TODO: a proper fix to this workaround
if(WITH_FHS)
    file(
        CREATE_LINK
            ${OUTDIR}/${GRASS_INSTALL_DEMODIR}
            ${RUNTIME_GISBASE}/demolocation
        SYMBOLIC
    )
    file(MAKE_DIRECTORY "${RUNTIME_GISBASE}/gui/wxpython")
    file(
        CREATE_LINK
            ${OUTDIR}/${GRASS_INSTALL_GUIDIR}/wxpython/xml
            ${RUNTIME_GISBASE}/gui/wxpython/xml
        SYMBOLIC
    )
endif()

include(set_compiler_flags)
set_compiler_flags()
include(Configure)

include(repo_status)
repo_status("${CMAKE_CURRENT_LIST_DIR}")

enable_testing()

include(build_module)
include(build_program)
include(build_program_in_subdir)
include(build_library_in_subdir)
include(copy_python_files_in_subdir)
include(build_script_in_subdir)
include(build_gui_in_subdir)
include(generate_docs)

set(MKHTML_PY ${CMAKE_BINARY_DIR}/utils/mkhtml.py)
set(MKMARKDOWN_PY ${CMAKE_BINARY_DIR}/utils/mkmarkdown.py)
set(THUMBNAILS_PY ${CMAKE_BINARY_DIR}/utils/thumbnails.py)
set(MD2MAN ${CMAKE_BINARY_DIR}/utils/g.md2man.py)

set(sep ":")
set(env_path "$ENV{PATH}")
set(env_pythonpath "$ENV{PYTHONPATH}")
if(WIN32)
    set(sep "\\\;")
    string(REPLACE ";" "${sep}" env_path "${env_path}")
    string(REPLACE ";" "${sep}" env_pythonpath "${env_pythonpath}")
    set(path_env
        "${BIN_DIR}/$<CONFIG>${sep}${BIN_DIR}${sep}${SCRIPTS_DIR}${sep}${env_path}${sep}${LIB_DIR}"
    )
    set(platform_env "GRASS_PYTHON=${Python3_EXECUTABLE}")
else()
    set(path_env
        "${BIN_DIR}/$<CONFIG>${sep}${BIN_DIR}${sep}${SCRIPTS_DIR}${sep}${env_path}"
    )
    set(platform_env
        "LD_LIBRARY_PATH=${LIB_DIR}/$<CONFIG>${sep}${LIB_DIR}${sep}$ENV{LD_LIBRARY_PATH}"
    )
endif()

set(grass_env_command
    ${CMAKE_COMMAND}
    -E
    env
    "PATH=${path_env}"
    ${platform_env}
    "PYTHONPATH=${ETC_PYTHON_DIR}${sep}${GUI_WXPYTHON_DIR}${sep}${env_pythonpath}"
    "GISBASE=${RUN_GISBASE_NATIVE}"
    "GISRC=${GISRC}"
    "LC_ALL=C"
    "LANG=C"
    "GRASS_COLORSDIR=${RUNTIME_GRASS_COLORSDIR}"
    "GRASS_DOCDIR=${RUNTIME_GRASS_DOCDIR}"
    "GRASS_ETCDIR=${RUNTIME_GRASS_ETCDIR}"
    "GRASS_FONTSDIR=${RUNTIME_GRASS_FONTSDIR}"
    "GRASS_GRAPHICSDIR=${RUNTIME_GRASS_GRAPHICSDIR}"
    "GRASS_GUIRESDIR=${RUNTIME_GRASS_GUIRESDIR}"
    "GRASS_GUISCRIPTDIR=${RUNTIME_GRASS_GUISCRIPTDIR}"
    "GRASS_GUIWXDIR=${GUI_WXPYTHON_DIR}"
    "GRASS_LOCALEDIR=${RUNTIME_GRASS_LOCALEDIR}"
    "GRASS_MISCDIR=${RUNTIME_GRASS_MISCDIR}"
    "GRASS_MKDOCSDIR=${RUNTIME_GRASS_MKDOCSDIR}"
    "ARCH=${BUILD_ARCH}"
    "ARCH_DISTDIR=${RUN_GISBASE_NATIVE}"
    "LANGUAGE=C"
    "MODULE_TOPDIR=${MODULE_TOPDIR}"
    "HTMLDIR=${DOC_DIR}"
    "VERSION_NUMBER=\"${GRASS_VERSION_NUMBER}\""
    "VERSION_DATE=\"${GRASS_VERSION_DATE}\""
)

set(NO_HTML_DESCR_TARGETS "g.parser;ximgview;test.raster3d.lib")

add_subdirectory(demolocation)

add_subdirectory(include)

set(modules_list "" CACHE INTERNAL "list of modules")

add_subdirectory(lib)
add_subdirectory(python)
add_subdirectory(utils)

set(ALL_SUBDIRS
    db
    display
    general
    imagery
    misc
    ps
    raster
    raster3d
    scripts
    temporal
    vector
)

foreach(d ${ALL_SUBDIRS})
    add_subdirectory(${d})
endforeach()

if(WITH_GUI)
    add_subdirectory(gui)
else()
    # g.search.modules needs the list of tools also without the GUI. With the
    # GUI, the list is built in gui/wxpython with dependencies on GUI targets.
    set(module_items_xml
        "${OUTDIR}/${GRASS_INSTALL_GUIDIR}/wxpython/xml/module_items.xml"
    )
    add_custom_command(
        OUTPUT "${module_items_xml}"
        COMMAND
            ${grass_env_command} ${Python3_EXECUTABLE}
            ${CMAKE_SOURCE_DIR}/gui/wxpython/tools/build_modules_xml.py >
            "${module_items_xml}"
        DEPENDS ${CMAKE_SOURCE_DIR}/gui/wxpython/tools/build_modules_xml.py
        COMMENT "Generating the list of tools..."
        VERBATIM
    )
    add_custom_target(build_modules_items_xml ALL DEPENDS "${module_items_xml}")
    add_dependencies(build_modules_items_xml ALL_MODULES)
    install(
        FILES "${module_items_xml}"
        DESTINATION "${GRASS_INSTALL_GUIDIR}/wxpython/xml"
    )
endif()

add_custom_target(
    ALL_MODULES
    DEPENDS ${modules_list}
    COMMENT "Building all modules."
)
set_target_properties(ALL_MODULES PROPERTIES FOLDER Misc)

if(WITH_DOCS)
    add_subdirectory(doc)
    add_subdirectory(man)
    install(
        DIRECTORY ${OUTDIR}/${GRASS_INSTALL_DOCDIR}/
        DESTINATION ${GRASS_INSTALL_DOCDIR}
    )
    # The build-mkdocs target leaves a cache of the site generator there.
    install(
        DIRECTORY ${OUTDIR}/${GRASS_INSTALL_MKDOCSDIR}/
        DESTINATION ${GRASS_INSTALL_MKDOCSDIR}
        PATTERN ".cache" EXCLUDE
    )
    install(
        DIRECTORY ${OUTDIR}/${GRASS_INSTALL_MANDIR}/
        DESTINATION ${GRASS_INSTALL_MANDIR}
    )
endif()

# The thumbnails in GRASS_GRAPHICSDIR are used by the GUI at runtime (the
# color table selection widget), so they are generated regardless of
# WITH_DOCS; the documentation trees get their own copies.
add_custom_target(
    r_colors_thumbnails
    ALL
    COMMAND
        ${CMAKE_COMMAND} -E make_directory
        ${OUTDIR}/${GRASS_INSTALL_GRAPHICSDIR}/colortables
    COMMAND
        ${grass_env_command} ${Python3_EXECUTABLE} ${THUMBNAILS_PY}
        ${OUTDIR}/${GRASS_INSTALL_GRAPHICSDIR}/colortables
    BYPRODUCTS ${OUTDIR}/${GRASS_INSTALL_GRAPHICSDIR}/colortables
    COMMENT "Creating thumbnails"
    DEPENDS ALL_MODULES generate_fontcap
)
set_target_properties(r_colors_thumbnails PROPERTIES FOLDER Misc)
install(
    DIRECTORY ${OUTDIR}/${GRASS_INSTALL_GRAPHICSDIR}/colortables
    DESTINATION ${GRASS_INSTALL_GRAPHICSDIR}
)
if(WITH_DOCS)
    add_custom_command(
        TARGET r_colors_thumbnails
        POST_BUILD
        COMMAND
            ${CMAKE_COMMAND} -E copy_directory
            ${OUTDIR}/${GRASS_INSTALL_GRAPHICSDIR}/colortables
            ${OUTDIR}/${GRASS_INSTALL_DOCDIR}/colortables
        COMMAND
            ${CMAKE_COMMAND} -E copy_directory
            ${OUTDIR}/${GRASS_INSTALL_GRAPHICSDIR}/colortables
            ${OUTDIR}/${GRASS_INSTALL_MKDOCSDIR}/source/colortables
        COMMENT "Copying thumbnails to the documentation trees"
    )
endif()

set(misc_files
    AUTHORS
    CITING
    contributors_extra.csv
    contributors.csv
    COPYING
    GPL.TXT
    INSTALL.md
    REQUIREMENTS.md
    translators.csv
)
install(FILES ${misc_files} DESTINATION ${GRASS_INSTALL_MISCDIR})

if(WITH_NLS)
    add_subdirectory(locale)
endif()

# TODO: To be discussed - add_subdirectory(testsuite) - add_subdirectory(macosx)

if(WITH_X11)
    build_program_in_subdir(visualization/ximgview DEPENDS grass_gis X11::X11)
endif()

add_subdirectory(cmake)
include(CMakePackageConfigHelpers)
configure_package_config_file(
    GRASSConfig.cmake.in
    ${CMAKE_CURRENT_BINARY_DIR}/GRASSConfig.cmake
    INSTALL_DESTINATION ${GRASS_INSTALL_CMAKECONFDIR}/GRASS
)
write_basic_package_version_file(
    ${CMAKE_CURRENT_BINARY_DIR}/GRASSConfigVersion.cmake
    VERSION ${GRASS_VERSION_STRING}
    COMPATIBILITY ExactVersion
)
install(
    FILES
        ${CMAKE_CURRENT_BINARY_DIR}/GRASSConfig.cmake
        ${CMAKE_CURRENT_BINARY_DIR}/GRASSConfigVersion.cmake
    DESTINATION ${GRASS_INSTALL_CMAKECONFDIR}/GRASS
)

set_property(GLOBAL PROPERTY USE_FOLDERS YES)
