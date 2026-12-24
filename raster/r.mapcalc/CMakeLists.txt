flex_target(mapcalc_lex.c mapcalc.l ${CMAKE_CURRENT_BINARY_DIR}/mapcalc_lex.c)
bison_target(mapcalc.tab.c mapcalc.y ${CMAKE_CURRENT_BINARY_DIR}/mapcalc.tab.c)
add_flex_bison_dependency(mapcalc_lex.c mapcalc.tab.c)
set_source_files_properties(${CMAKE_CURRENT_BINARY_DIR}/mapcalc_lex.c GENERATED)
set_source_files_properties(${CMAKE_CURRENT_BINARY_DIR}/mapcalc.tab.c GENERATED)

set(r_mapcalc_common_SRCS
    column_shift.c
    evaluate.c
    expression.c
    function.c
    main.c
    xrowcol.c
    ${CMAKE_CURRENT_BINARY_DIR}/mapcalc.tab.c
    ${CMAKE_CURRENT_BINARY_DIR}/mapcalc_lex.c
)

set(r_mapcalc_SRCS
    ${r_mapcalc_common_SRCS}
    map.c
    xarea.c
    xcoor.c
    xres.c
)
set(r3_mapcalc_SRCS
    ${r_mapcalc_common_SRCS}
    map3.c
    xarea.c
    xcoor3.c
    xres3.c
)

build_program(
    NAME r.mapcalc
    SOURCES "${r_mapcalc_SRCS}"
    DEPENDS grass_btree grass_calc grass_gis grass_raster
    OPTIONAL_DEPENDS
        OpenMP::OpenMP_C
        Readline::History
        Readline::Readline
        Threads::Threads
)

build_program(
    NAME r3.mapcalc
    SOURCES "${r3_mapcalc_SRCS}"
    DEPENDS grass_btree grass_calc grass_gis grass_raster grass_raster3d
    OPTIONAL_DEPENDS Readline::History Readline::Readline Threads::Threads
)

# mapcalc_lex.c is attached to both targets, work around this with build
# dependency chain
add_dependencies(r3.mapcalc r.mapcalc)
