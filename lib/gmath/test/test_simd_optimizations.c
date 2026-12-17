/*****************************************************************************
 *
 * MODULE:       Grass gmath Library
 * AUTHOR(S):    GRASS Development Team
 *
 * PURPOSE:      Tests for the OpenMP/SIMD optimized gmath routines
 *
 * SPDX-FileCopyrightText: 2026 GRASS Development Team
 * SPDX-License-Identifier: GPL-2.0-or-later
 *
 *****************************************************************************/

#include <math.h>
#include <stdlib.h>

#ifdef _OPENMP
#include <omp.h>
#endif

#include <grass/gis.h>
#include <grass/gmath.h>

#include "test_gmath_lib.h"

#define TEST_VECTOR_SIZE  4096
#define TEST_SYSTEM_SIZE  64
#define TEST_THREADS_SIZE 3

static int close_enough(double actual, double expected)
{
    double scale = fabs(expected);

    if (scale < 1.0)
        scale = 1.0;

    return fabs(actual - expected) <= 1e-6 * scale;
}

static void set_threads(int threads)
{
#ifdef _OPENMP
    omp_set_num_threads(threads);
#else
    (void)threads;
#endif
}

static int test_blas_level_1(void)
{
    double *x = G_alloc_vector(TEST_VECTOR_SIZE);
    double *y = G_alloc_vector(TEST_VECTOR_SIZE);
    double *z = G_alloc_vector(TEST_VECTOR_SIZE);
    float *xf = (float *)G_malloc(TEST_VECTOR_SIZE * sizeof(float));
    float *yf = (float *)G_malloc(TEST_VECTOR_SIZE * sizeof(float));
    int *xi = (int *)G_malloc(TEST_VECTOR_SIZE * sizeof(int));
    int *zi = (int *)G_malloc(TEST_VECTOR_SIZE * sizeof(int));
    double expected_dot = 0.0;
    double expected_square_sum = 0.0;
    double expected_asum = 0.0;
    double expected_max = 0.0;
    double value;
    float fvalue;
    int ivalue;
    int errors = 0;
    int i;

    for (i = 0; i < TEST_VECTOR_SIZE; i++) {
        x[i] = (i % 17) - 8.0;
        y[i] = (i % 13) - 6.0;
        xf[i] = (float)x[i];
        yf[i] = (float)y[i];
        xi[i] = (int)x[i];
        expected_dot += x[i] * y[i];
        expected_square_sum += x[i] * x[i];
        expected_asum += fabs(x[i]);
        if (expected_max < fabs(x[i]))
            expected_max = fabs(x[i]);
    }

    for (int t = 0; t < TEST_THREADS_SIZE; t++) {
        int threads = 1 << t;

        set_threads(threads);

        G_math_d_x_dot_y(x, y, &value, TEST_VECTOR_SIZE);
        if (!close_enough(value, expected_dot)) {
            G_warning("d_x_dot_y with %d threads: %g != %g", threads, value,
                      expected_dot);
            errors++;
        }

        G_math_d_euclid_norm(x, &value, TEST_VECTOR_SIZE);
        if (!close_enough(value, sqrt(expected_square_sum))) {
            G_warning("d_euclid_norm with %d threads: %g != %g", threads, value,
                      sqrt(expected_square_sum));
            errors++;
        }

        G_math_d_asum_norm(x, &value, TEST_VECTOR_SIZE);
        if (!close_enough(value, expected_asum)) {
            G_warning("d_asum_norm with %d threads: %g != %g", threads, value,
                      expected_asum);
            errors++;
        }

        G_math_d_max_norm(x, &value, TEST_VECTOR_SIZE);
        if (value != expected_max) {
            G_warning("d_max_norm with %d threads: %g != %g", threads, value,
                      expected_max);
            errors++;
        }

        G_math_d_ax_by(x, y, z, 2.0, -3.0, TEST_VECTOR_SIZE);
        for (i = 0; i < TEST_VECTOR_SIZE; i++) {
            if (z[i] != 2.0 * x[i] - 3.0 * y[i]) {
                G_warning("d_ax_by with %d threads at %d", threads, i);
                errors++;
                break;
            }
        }

        G_math_f_x_dot_y(xf, yf, &fvalue, TEST_VECTOR_SIZE);
        if (!close_enough(fvalue, expected_dot)) {
            G_warning("f_x_dot_y with %d threads: %g != %g", threads,
                      (double)fvalue, expected_dot);
            errors++;
        }

        G_math_f_max_norm(xf, &fvalue, TEST_VECTOR_SIZE);
        if (fvalue != (float)expected_max) {
            G_warning("f_max_norm with %d threads: %g != %g", threads,
                      (double)fvalue, expected_max);
            errors++;
        }

        G_math_i_x_dot_y(xi, xi, &value, TEST_VECTOR_SIZE);
        {
            double expected_int_dot = 0.0;

            for (i = 0; i < TEST_VECTOR_SIZE; i++)
                expected_int_dot += (double)xi[i] * xi[i];
            if (value != expected_int_dot) {
                G_warning("i_x_dot_y with %d threads: %g != %g", threads, value,
                          expected_int_dot);
                errors++;
            }
        }

        G_math_i_max_norm(xi, &ivalue, TEST_VECTOR_SIZE);
        if (ivalue != (int)expected_max) {
            G_warning("i_max_norm with %d threads: %d != %d", threads, ivalue,
                      (int)expected_max);
            errors++;
        }

        G_math_i_ax_by(xi, xi, zi, 2, -3, TEST_VECTOR_SIZE);
        for (i = 0; i < TEST_VECTOR_SIZE; i++) {
            if (zi[i] != -xi[i]) {
                G_warning("i_ax_by with %d threads at %d", threads, i);
                errors++;
                break;
            }
        }
    }

    G_free(x);
    G_free(y);
    G_free(z);
    G_free(xf);
    G_free(yf);
    G_free(xi);
    G_free(zi);

    return errors;
}

static int test_complex_mult(void)
{
    double *v1[2], *v2[2], *v3[2];
    double expected_real, expected_imag;
    int errors = 0;
    int i;

    for (i = 0; i < 2; i++) {
        v1[i] = G_alloc_vector(TEST_VECTOR_SIZE);
        v2[i] = G_alloc_vector(TEST_VECTOR_SIZE);
        v3[i] = G_alloc_vector(TEST_VECTOR_SIZE);
    }

    for (i = 0; i < TEST_VECTOR_SIZE; i++) {
        v1[0][i] = i + 1;
        v1[1][i] = -i;
        v2[0][i] = 2 * i + 1;
        v2[1][i] = 3;
    }

    set_threads(1);
    G_math_complex_mult(v1, TEST_VECTOR_SIZE, v2, TEST_VECTOR_SIZE, v3,
                        TEST_VECTOR_SIZE);
    for (i = 0; i < TEST_VECTOR_SIZE; i++) {
        expected_real = v1[0][i] * v2[0][i] - v1[1][i] * v2[1][i];
        expected_imag = v1[0][i] * v2[1][i] + v2[0][i] * v1[1][i];
        if (v3[0][i] != expected_real || v3[1][i] != expected_imag) {
            G_warning("complex_mult at %d: %g + %gi != %g + %gi", i, v3[0][i],
                      v3[1][i], expected_real, expected_imag);
            errors++;
            break;
        }
    }

    /* Unequal input sizes use the shorter vector and zero the remainder. */
    set_threads(4);
    G_math_complex_mult(v1, 3, v2, 8, v3, 8);
    for (i = 0; i < 8; i++) {
        if (i < 3) {
            expected_real = v1[0][i] * v2[0][i] - v1[1][i] * v2[1][i];
            expected_imag = v1[0][i] * v2[1][i] + v2[0][i] * v1[1][i];
            if (v3[0][i] != expected_real || v3[1][i] != expected_imag) {
                G_warning("complex_mult with unequal sizes at %d", i);
                errors++;
            }
        }
        else if (v3[0][i] != 0.0 || v3[1][i] != 0.0) {
            G_warning("complex_mult did not zero element %d", i);
            errors++;
        }
    }

    for (i = 0; i < 2; i++) {
        G_free(v1[i]);
        G_free(v2[i]);
        G_free(v3[i]);
    }

    return errors;
}

static int check_jacobi_solution(double *x, int rows, const char *solver)
{
    int errors = 0;
    int i;

    for (i = 0; i < rows; i++) {
        double expected = (i % 7) + 1;

        if (!close_enough(x[i], expected)) {
            G_warning("%s result at %d: %.15g != %.15g", solver, i, x[i],
                      expected);
            errors++;
            break;
        }
    }

    return errors;
}

static int test_jacobi_solvers(void)
{
    double **A = G_alloc_matrix(TEST_SYSTEM_SIZE, TEST_SYSTEM_SIZE);
    double *b = G_alloc_vector(TEST_SYSTEM_SIZE);
    double *x = G_alloc_vector(TEST_SYSTEM_SIZE);
    G_math_spvector **Asp = G_math_alloc_spmatrix(TEST_SYSTEM_SIZE);
    int errors = 0;
    int i, j, t;

    for (i = 0; i < TEST_SYSTEM_SIZE; i++)
        for (j = 0; j < TEST_SYSTEM_SIZE; j++)
            A[i][j] = (i == j) ? 4.0 * TEST_SYSTEM_SIZE : 1.0;

    for (i = 0; i < TEST_SYSTEM_SIZE; i++) {
        G_math_spvector *row = G_math_alloc_spvector(TEST_SYSTEM_SIZE);

        b[i] = 0.0;
        for (j = 0; j < TEST_SYSTEM_SIZE; j++) {
            row->values[j] = A[i][j];
            row->index[j] = j;
            b[i] += A[i][j] * ((j % 7) + 1);
        }
        G_math_add_spvector(Asp, row, i);
    }

    for (t = 0; t < TEST_THREADS_SIZE; t++) {
        int threads = 1 << t;

        set_threads(threads);

        for (i = 0; i < TEST_SYSTEM_SIZE; i++)
            x[i] = 0.0;
        G_math_solver_jacobi(A, x, b, TEST_SYSTEM_SIZE, 1000, 1.0, 1e-12);
        errors += check_jacobi_solution(x, TEST_SYSTEM_SIZE, "dense Jacobi");

        for (i = 0; i < TEST_SYSTEM_SIZE; i++)
            x[i] = 0.0;
        G_math_solver_sparse_jacobi(Asp, x, b, TEST_SYSTEM_SIZE, 1000, 1.0,
                                    1e-12);
        errors += check_jacobi_solution(x, TEST_SYSTEM_SIZE, "sparse Jacobi");
    }

    G_math_free_spmatrix(Asp, TEST_SYSTEM_SIZE);
    G_free_matrix(A);
    G_free_vector(b);
    G_free_vector(x);

    return errors;
}

int unit_test_simd_optimizations(void)
{
    int errors = 0;

    set_threads(1);
    errors += test_blas_level_1();
    errors += test_complex_mult();
    errors += test_jacobi_solvers();
    set_threads(1);

    if (errors == 0)
        G_message("SIMD/OpenMP optimized gmath routines passed");

    return errors;
}
