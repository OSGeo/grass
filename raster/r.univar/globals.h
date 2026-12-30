/*
 *  Calculates univariate statistics from the non-null cells
 *
 *   SPDX-FileCopyrightText: 2004-2010 GRASS Development Team
 *   SPDX-License-Identifier: GPL-2.0-or-later
 *   Author(s): Soeren Gebbert
 *              Based on r.univar from Hamish Bowman, University of Otago, New
 *              Zealand and Martin Landa zonal loop by Markus Metz
 *
 */

#ifndef _GLOBALS_H_
#define _GLOBALS_H_

#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <grass/gis.h>
#include <grass/raster3d.h>
#include <grass/raster.h>
#include <grass/glocale.h>

/*- Parameters and global variables -----------------------------------------*/
typedef struct {
    double sum;
    double sumsq;
    double min;
    double max;
    unsigned int n_perc;
    double *perc;
    double sum_abs;
    size_t n;
    size_t size;
    DCELL *dcell_array;
    FCELL *fcell_array;
    CELL *cell_array;
    int map_type;
    void *nextp;
    size_t n_alloc;
    int first;
} univar_stat;

typedef struct {
    CELL min, max, n_zones;
    struct Categories cats;
    char *sep;
} zone_type;

/* command line options are the same for raster and raster3d maps */
typedef struct {
    struct Option *inputfile, *zonefile, *percentile, *output_file, *separator,
        *nprocs, *format;
    struct Flag *shell_style, *extended, *table, *use_rast_region;
} param_type;

extern param_type param;
extern zone_type zone_info;

enum OutputFormat { PLAIN, JSON, SHELL, CSV };

/* fn prototypes */
void heapsort_double(double *data, size_t n);
void heapsort_float(float *data, size_t n);
void heapsort_int(int *data, size_t n);
void select_double(double *data, size_t n, const size_t *pos, size_t n_pos);
void select_float(float *data, size_t n, const size_t *pos, size_t n_pos);
void select_int(int *data, size_t n, const size_t *pos, size_t n_pos);
int print_stats(univar_stat *stats, enum OutputFormat format);
int print_stats_table(univar_stat *stats);
univar_stat *create_univar_stat_struct(int map_type, int n_perc);
void free_univar_stat_struct(univar_stat *stats);
univar_stat *univar_stat_with_percentiles(int map_type);

#endif
