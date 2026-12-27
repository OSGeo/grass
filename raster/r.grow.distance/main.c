/****************************************************************************
 *
 * MODULE:       r.grow.distance
 *
 * AUTHOR(S):    Marjorie Larson - CERL
 *               Glynn Clements
 *
 * PURPOSE:      Generates a raster map layer with contiguous areas
 *               grown by one cell.
 *
 * SPDX-FileCopyrightText: 2006-2021 GRASS Development Team
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 ***************************************************************************/

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <grass/gis.h>
#include <grass/raster.h>
#include <grass/glocale.h>

static struct Cell_head window;
static int nrows, ncols;
static DCELL *in_row;
static CELL *old_x_row, *old_y_row;
static CELL *new_x_row, *new_y_row;
static DCELL *dist_row;
static DCELL *old_val_row, *new_val_row;
static double (*distance)(double dx, double dy);
static double xres, yres;

static double distance_euclidean_squared(double dx, double dy)
{
    return dx * dx + dy * dy;
}

static double distance_maximum(double dx, double dy)
{
    return MAX(fabs(dx), fabs(dy));
}

static double distance_manhattan(double dx, double dy)
{
    return fabs(dx) + fabs(dy);
}

static double geodesic_distance(int x1, int y1, int x2, int y2)
{
    double lat1 = Rast_row_to_northing(y1 + 0.5, &window);
    double lat2 = Rast_row_to_northing(y2 + 0.5, &window);
    double lon1 = Rast_col_to_easting(x1 + 0.5, &window);
    double lon2 = Rast_col_to_easting(x2 + 0.5, &window);

    return G_geodesic_distance(lon1, lat1, lon2, lat2);
}

void swap_rows(void)
{
    CELL *temp;
    DCELL *dtemp;

    temp = old_x_row;
    old_x_row = new_x_row;
    new_x_row = temp;

    temp = old_y_row;
    old_y_row = new_y_row;
    new_y_row = temp;

    if (new_val_row) {
        dtemp = old_val_row;
        old_val_row = new_val_row;
        new_val_row = dtemp;
    }
}

static void check(int row, int col, int dx, int dy)
{
    const CELL *xrow = dy ? old_x_row : new_x_row;
    const CELL *yrow = dy ? old_y_row : new_y_row;
    const DCELL *vrow = dy ? old_val_row : new_val_row;
    int x, y;
    double d;

    if (dist_row[col] == 0)
        return;

    if (col + dx < 0)
        return;

    if (col + dx >= ncols)
        return;

    if (Rast_is_c_null_value(&xrow[col + dx]))
        return;

    x = xrow[col + dx] + dx;
    y = yrow[col + dx] + dy;
    d = distance ? (*distance)(xres * x, yres * y)
                 : geodesic_distance(col, row, col + x, row + y);

    if (!Rast_is_d_null_value(&dist_row[col]) && dist_row[col] < d)
        return;

    dist_row[col] = d;
    if (new_val_row)
        new_val_row[col] = vrow[col + dx];
    new_x_row[col] = x;
    new_y_row[col] = y;
}

/* For a fixed output row, each column with a source contributes a parabola
 * (x - col)^2 * xres^2 + (row - source[col])^2 * yres^2. Return the first
 * integer column where the right parabola wins. On ties r.grow prefers the
 * northernmost source, then the westernmost. */
static int first_win(int left, int right, int row, const CELL *source)
{
    double dy_left = (row - source[left]) * yres;
    double dy_right = (row - source[right]) * yres;
    double cross = (left + (double)right) / 2 +
                   (dy_right - dy_left) * (dy_right + dy_left) /
                       (2 * xres * xres * (right - left));
    int col;
    double dl, dr;

    if (cross < 0)
        return 0;
    if (cross > ncols - 1)
        return ncols;

    /* Compare at the nearest integer to avoid rounding a tie away. */
    col = (int)(cross + 0.5);
    dl = distance_euclidean_squared((col - left) * xres, dy_left);
    dr = distance_euclidean_squared((col - right) * xres, dy_right);
    if (dr < dl || (dr == dl && source[right] < source[left]))
        return col;
    return col + 1;
}

/* Build the lower envelope of the parabolas in linear time. Each site
 * enters the stack once and is removed if its interval becomes empty.
 * See Felzenszwalb and Huttenlocher, Distance Transforms of Sampled
 * Functions (2012). */
static void euclidean_row(int row, const CELL *source, const DCELL *values,
                          CELL *sites, CELL *starts, DCELL *result)
{
    int top = -1;

    for (int col = 0; col < ncols; col++) {
        int start = 0;

        if (Rast_is_c_null_value(&source[col]))
            continue;
        while (top >= 0) {
            start = first_win(sites[top], col, row, source);
            if (start > starts[top])
                break;
            top--;
        }
        if (start < ncols) {
            sites[++top] = col;
            starts[top] = start;
        }
    }

    if (top < 0) {
        Rast_set_d_null_value(dist_row, ncols);
        if (values)
            Rast_set_d_null_value(result, ncols);
        return;
    }

    for (int col = ncols - 1; col >= 0; col--) {
        int site;

        if (col < starts[top])
            top--;
        site = sites[top];
        dist_row[col] = distance_euclidean_squared(
            (col - site) * xres, (row - source[site]) * yres);
        if (values)
            result[col] = values[site];
    }
}

int main(int argc, char **argv)
{
    struct GModule *module;
    struct {
        struct Option *in, *dist, *val, *met, *min, *max;
    } opt;
    struct {
        struct Flag *m, *n;
    } flag;
    const char *in_name;
    const char *dist_name;
    const char *val_name;
    int in_fd;
    int dist_fd, val_fd = -1;
    char *temp_name;
    int temp_fd;
    off_t row_size;
    int row, col;
    struct Colors colors;
    struct History hist;
    DCELL *out_row, *dist_row_max, *val_row_max;
    double scale = 1.0;
    double mindist, maxdist;
    int invert, euclidean;

    G_gisinit(argv[0]);

    module = G_define_module();
    G_add_keyword(_("raster"));
    G_add_keyword(_("distance"));
    G_add_keyword(_("proximity"));
    module->description =
        _("Generates a raster map containing distances to nearest raster "
          "features and/or the value of the nearest non-null cell.");

    opt.in = G_define_standard_option(G_OPT_R_INPUT);

    opt.dist = G_define_standard_option(G_OPT_R_OUTPUT);
    opt.dist->key = "distance";
    opt.dist->required = NO;
    opt.dist->description = _("Name for distance output raster map");
    opt.dist->guisection = _("Output");

    opt.val = G_define_standard_option(G_OPT_R_OUTPUT);
    opt.val->key = "value";
    opt.val->required = NO;
    opt.val->description = _("Name for value output raster map");
    opt.val->guisection = _("Output");

    opt.met = G_define_option();
    opt.met->key = "metric";
    opt.met->type = TYPE_STRING;
    opt.met->required = NO;
    opt.met->description = _("Metric");
    opt.met->options = "euclidean,squared,maximum,manhattan,geodesic";
    opt.met->answer = "euclidean";

    opt.min = G_define_option();
    opt.min->key = "minimum_distance";
    opt.min->type = TYPE_DOUBLE;
    opt.min->required = NO;
    opt.min->description = _("Minimum distance threshold");

    opt.max = G_define_option();
    opt.max->key = "maximum_distance";
    opt.max->type = TYPE_DOUBLE;
    opt.max->required = NO;
    opt.max->description = _("Maximum distance threshold");

    flag.m = G_define_flag();
    flag.m->key = 'm';
    flag.m->description = _("Output distances in meters instead of map units");

    flag.n = G_define_flag();
    flag.n->key = 'n';
    flag.n->description = _("Calculate distance to nearest NULL cell");

    if (G_parser(argc, argv))
        exit(EXIT_FAILURE);

    in_name = opt.in->answer;
    dist_name = opt.dist->answer;
    val_name = opt.val->answer;

    dist_row_max = val_row_max = NULL;
    mindist = -1;
    if (opt.min->answer) {
        if (sscanf(opt.min->answer, "%lf", &mindist) != 1) {
            G_warning(_("Invalid %s value '%s', ignoring."), opt.min->key,
                      opt.min->answer);

            mindist = -1;
        }
    }

    maxdist = -1;
    if (opt.max->answer) {
        if (sscanf(opt.max->answer, "%lf", &maxdist) != 1) {
            G_warning(_("Invalid %s value '%s', ignoring."), opt.max->key,
                      opt.max->answer);

            maxdist = -1;
        }
    }

    if (mindist > 0 && maxdist > 0 && mindist >= maxdist) {
        /* GTC error because given minimum_distance is not smaller than
         * given maximum_distance */
        G_fatal_error(_("'%s' must be smaller than '%s'."), opt.min->key,
                      opt.max->key);
    }

    invert = flag.n->answer;
    if (mindist <= 0 && maxdist <= 0 && invert) {
        /* value output for distance to NULL cells makes sense
         * if mindist or maxdist is given */
        if (!dist_name)
            G_fatal_error(
                _("Distance output is required for distance to NULL cells"));
        if (val_name) {
            G_warning(
                _("Value output is meaningless for distance to NULL cells"));
            val_name = NULL;
        }
    }

    if (!dist_name && !val_name)
        G_fatal_error(_("At least one of distance= and value= must be given"));

    if (mindist > 0 || maxdist > 0) {
        dist_row_max = Rast_allocate_d_buf();
        if (val_name)
            val_row_max = Rast_allocate_d_buf();
    }

    G_get_window(&window);

    if (strcmp(opt.met->answer, "euclidean") == 0)
        distance = &distance_euclidean_squared;
    else if (strcmp(opt.met->answer, "squared") == 0)
        distance = &distance_euclidean_squared;
    else if (strcmp(opt.met->answer, "maximum") == 0)
        distance = &distance_maximum;
    else if (strcmp(opt.met->answer, "manhattan") == 0)
        distance = &distance_manhattan;
    else if (strcmp(opt.met->answer, "geodesic") == 0) {
        double a, e2;

        if (window.proj != PROJECTION_LL)
            G_fatal_error(_("metric=geodesic is only valid for lat/lon"));
        distance = NULL;
        G_get_ellipsoid_parameters(&a, &e2);
        G_begin_geodesic_distance(a, e2);
    }
    else
        G_fatal_error(_("Unknown metric: '%s'"), opt.met->answer);

    if (flag.m->answer) {
        if (window.proj == PROJECTION_LL &&
            strcmp(opt.met->answer, "geodesic") != 0) {
            G_fatal_error(_("Output distance in meters for lat/lon is only "
                            "possible with '%s=%s'"),
                          opt.met->key, "geodesic");
        }

        scale = G_database_units_to_meters_factor();
        if (strcmp(opt.met->answer, "squared") == 0)
            scale *= scale;
    }

    in_fd = Rast_open_old(in_name, "");

    if (dist_name)
        dist_fd = Rast_open_new(dist_name, DCELL_TYPE);

    if (val_name)
        val_fd = Rast_open_new(val_name, DCELL_TYPE);

    temp_name = G_tempfile();
    temp_fd = open(temp_name, O_RDWR | O_CREAT | O_EXCL, 0700);
    if (temp_fd < 0)
        G_fatal_error(_("Unable to create temporary file <%s>"), temp_name);

    nrows = window.rows;
    ncols = window.cols;
    euclidean = distance == distance_euclidean_squared;
    row_size = (off_t)ncols * (sizeof(CELL) + (val_name ? sizeof(DCELL) : 0));
    if (!euclidean)
        row_size += (off_t)ncols * (sizeof(CELL) + sizeof(DCELL));
    xres = window.ew_res;
    yres = window.ns_res;

    in_row = Rast_allocate_d_buf();

    if (val_name) {
        old_val_row = Rast_allocate_d_buf();
        new_val_row = Rast_allocate_d_buf();
    }

    old_x_row = Rast_allocate_c_buf();
    old_y_row = Rast_allocate_c_buf();
    new_x_row = Rast_allocate_c_buf();
    new_y_row = Rast_allocate_c_buf();

    dist_row = Rast_allocate_d_buf();

    if ((mindist > 0 || maxdist > 0 || dist_name) &&
        strcmp(opt.met->answer, "euclidean") == 0)
        out_row = Rast_allocate_d_buf();
    else
        out_row = dist_row;

    Rast_set_c_null_value(old_x_row, ncols);
    Rast_set_c_null_value(old_y_row, ncols);

    if (euclidean) {
        Rast_set_c_null_value(new_y_row, ncols);
        if (val_name)
            Rast_set_d_null_value(new_val_row, ncols);
    }

    G_message(_("Reading raster map <%s>..."), opt.in->answer);
    for (row = 0; row < nrows; row++) {
        int irow = nrows - 1 - row;

        G_percent(row, nrows, 2);

        Rast_get_d_row(in_fd, in_row, irow);

        if (euclidean) {
            /* Cache only the nearest source at or below each cell. */
            for (col = 0; col < ncols; col++) {
                if (Rast_is_d_null_value(&in_row[col]) == invert) {
                    new_y_row[col] = irow;
                    if (val_name)
                        new_val_row[col] = in_row[col];
                }
            }
            if (write(temp_fd, new_y_row, ncols * sizeof(CELL)) !=
                    (ssize_t)(ncols * sizeof(CELL)) ||
                (val_name &&
                 write(temp_fd, new_val_row, ncols * sizeof(DCELL)) !=
                     (ssize_t)(ncols * sizeof(DCELL))))
                G_fatal_error(_("File writing error in %s() %d:%s"), __func__,
                              errno, strerror(errno));
            continue;
        }

        Rast_set_c_null_value(new_x_row, ncols);
        Rast_set_c_null_value(new_y_row, ncols);

        Rast_set_d_null_value(dist_row, ncols);

        for (col = 0; col < ncols; col++) {
            if (Rast_is_d_null_value(&in_row[col]) == invert) {
                new_x_row[col] = 0;
                new_y_row[col] = 0;
                dist_row[col] = 0;
                if (val_name)
                    new_val_row[col] = in_row[col];
            }
        }

        for (col = 0; col < ncols; col++)
            check(irow, col, -1, 0);

        for (col = ncols - 1; col >= 0; col--)
            check(irow, col, 1, 0);

        for (col = 0; col < ncols; col++) {
            check(irow, col, -1, 1);
            check(irow, col, 0, 1);
            check(irow, col, 1, 1);
        }

        if (write(temp_fd, new_x_row, ncols * sizeof(CELL)) < 0)
            G_fatal_error(_("File writing error in %s() %d:%s"), __func__,
                          errno, strerror(errno));
        if (write(temp_fd, new_y_row, ncols * sizeof(CELL)) < 0)
            G_fatal_error(_("File writing error in %s() %d:%s"), __func__,
                          errno, strerror(errno));
        if (write(temp_fd, dist_row, ncols * sizeof(DCELL)) < 0)
            G_fatal_error(_("File writing error in %s() %d:%s"), __func__,
                          errno, strerror(errno));
        if (val_name && write(temp_fd, new_val_row, ncols * sizeof(DCELL)) < 0)
            G_fatal_error(_("File writing error in %s() %d:%s"), __func__,
                          errno, strerror(errno));

        swap_rows();
    }

    G_percent(row, nrows, 2);

    Rast_close(in_fd);

    Rast_set_c_null_value(old_x_row, ncols);
    Rast_set_c_null_value(old_y_row, ncols);

    G_message(_("Writing output raster maps..."));
    for (row = 0; row < nrows; row++) {
        int irow = nrows - 1 - row;
        off_t offset = (off_t)irow * row_size;

        G_percent(row, nrows, 2);

        if (lseek(temp_fd, offset, SEEK_SET) == -1) {
            int err = errno;
            G_fatal_error(_("File read/write operation failed: %s (%d)"),
                          strerror(err), err);
        }

        if (euclidean) {
            if (read(temp_fd, new_y_row, ncols * sizeof(CELL)) !=
                    (ssize_t)(ncols * sizeof(CELL)) ||
                (val_name &&
                 read(temp_fd, new_val_row, ncols * sizeof(DCELL)) !=
                     (ssize_t)(ncols * sizeof(DCELL))))
                G_fatal_error(_("File reading error in %s() %d:%s"), __func__,
                              errno, strerror(errno));

            /* Keep the last source above in old_y_row, independently of
             * which source wins the horizontal transform. */
            for (col = 0; col < ncols; col++) {
                if (new_y_row[col] == row) {
                    old_y_row[col] = row;
                    if (val_name)
                        old_val_row[col] = new_val_row[col];
                }
                else if (!Rast_is_c_null_value(&old_y_row[col]) &&
                         (Rast_is_c_null_value(&new_y_row[col]) ||
                          row - old_y_row[col] <= new_y_row[col] - row)) {
                    new_y_row[col] = old_y_row[col];
                    if (val_name)
                        new_val_row[col] = old_val_row[col];
                }
            }
            /* Reuse the x buffers for the envelope and the input buffer
             * for its output values. */
            euclidean_row(row, new_y_row, new_val_row, old_x_row, new_x_row,
                          in_row);
            if (val_name)
                memcpy(new_val_row, in_row, ncols * sizeof(DCELL));
        }
        else {
            if (read(temp_fd, new_x_row, ncols * sizeof(CELL)) < 0)
                G_fatal_error(_("File reading error in %s() %d:%s"), __func__,
                              errno, strerror(errno));
            if (read(temp_fd, new_y_row, ncols * sizeof(CELL)) < 0)
                G_fatal_error(_("File reading error in %s() %d:%s"), __func__,
                              errno, strerror(errno));
            if (read(temp_fd, dist_row, ncols * sizeof(DCELL)) < 0)
                G_fatal_error(_("File reading error in %s() %d:%s"), __func__,
                              errno, strerror(errno));
            if (val_name &&
                read(temp_fd, new_val_row, ncols * sizeof(DCELL)) < 0)
                G_fatal_error(_("File reading error in %s() %d:%s"), __func__,
                              errno, strerror(errno));

            for (col = 0; col < ncols; col++) {
                check(row, col, -1, -1);
                check(row, col, 0, -1);
                check(row, col, 1, -1);
            }

            for (col = 0; col < ncols; col++)
                check(row, col, -1, 0);

            for (col = ncols - 1; col >= 0; col--)
                check(row, col, 1, 0);
        }

        if (mindist > 0 || maxdist > 0) {
            /* do not modify dist_row or new_val_row,
             * thus copy */
            if (out_row != dist_row) {
                for (col = 0; col < ncols; col++) {
                    dist_row_max[col] = sqrt(dist_row[col]);
                }
            }
            else {
                for (col = 0; col < ncols; col++) {
                    dist_row_max[col] = dist_row[col];
                }
            }
            for (col = 0; col < ncols; col++) {
                if (scale != 1.0)
                    dist_row_max[col] *= scale;

                if (val_name)
                    val_row_max[col] = new_val_row[col];

                if (mindist > 0 && dist_row_max[col] < mindist) {
                    Rast_set_d_null_value(&dist_row_max[col], 1);
                    if (val_name)
                        Rast_set_d_null_value(&val_row_max[col], 1);
                }
                if (maxdist > 0 && dist_row_max[col] > maxdist) {
                    Rast_set_d_null_value(&dist_row_max[col], 1);
                    if (val_name)
                        Rast_set_d_null_value(&val_row_max[col], 1);
                }
            }
            if (dist_name)
                Rast_put_d_row(dist_fd, dist_row_max);
            if (val_name)
                Rast_put_d_row(val_fd, val_row_max);
        }
        else {
            if (dist_name) {
                if (out_row != dist_row)
                    for (col = 0; col < ncols; col++)
                        out_row[col] = sqrt(dist_row[col]);

                if (scale != 1.0)
                    for (col = 0; col < ncols; col++)
                        out_row[col] *= scale;

                Rast_put_d_row(dist_fd, out_row);
            }
            if (val_name)
                Rast_put_d_row(val_fd, new_val_row);
        }

        if (!euclidean)
            swap_rows();
    }

    G_percent(row, nrows, 2);

    close(temp_fd);
    remove(temp_name);

    if (dist_name)
        Rast_close(dist_fd);
    if (val_name)
        Rast_close(val_fd);

    if (val_name) {
        if (Rast_read_colors(in_name, "", &colors) < 0)
            G_fatal_error(_("Unable to read color table for raster map <%s>"),
                          in_name);
        Rast_write_colors(val_name, G_mapset(), &colors);

        Rast_short_history(val_name, "raster", &hist);
        Rast_set_history(&hist, HIST_DATSRC_1, in_name);
        Rast_append_format_history(&hist, "value of nearest feature");
        Rast_command_history(&hist);
        Rast_write_history(val_name, &hist);
    }

    if (dist_name) {
        Rast_short_history(dist_name, "raster", &hist);
        Rast_set_history(&hist, HIST_DATSRC_1, in_name);
        Rast_append_format_history(&hist, "%s distance to nearest feature",
                                   opt.met->answer);
        Rast_command_history(&hist);
        Rast_write_history(dist_name, &hist);
    }

    return EXIT_SUCCESS;
}
