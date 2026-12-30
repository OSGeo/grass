/*
 *   SPDX-FileCopyrightText: 2004-2007 GRASS Development Team
 *   SPDX-License-Identifier: GPL-2.0-or-later
 *   Author(s): 1998, 1999 Sebastian Cyris
 *              2007 modified by Soeren Gebbert
 *
 */

#include "globals.h"

static void downheap_int(int *array, size_t n, size_t k);
static void downheap_float(float *array, size_t n, size_t k);
static void downheap_double(double *array, size_t n, size_t k);

/* *************************************************************** */
/* *************************************************************** */
/* *************************************************************** */
void downheap_int(int *array, size_t n, size_t k)
{
    size_t j;
    int v;

    v = array[k];
    while (k <= n / 2) {
        j = k + k;

        if (j < n && array[j] < array[j + 1])
            j++;
        if (v >= array[j])
            break;

        array[k] = array[j];
        k = j;
    }

    array[k] = v;
}

/* *************************************************************** */
/* *************************************************************** */
/* *************************************************************** */
void downheap_float(float *array, size_t n, size_t k)
{
    size_t j;
    float v;

    v = array[k];
    while (k <= n / 2) {
        j = k + k;

        if (j < n && array[j] < array[j + 1])
            j++;
        if (v >= array[j])
            break;

        array[k] = array[j];
        k = j;
    }

    array[k] = v;
}

/* *************************************************************** */
/* *************************************************************** */
/* *************************************************************** */
void downheap_double(double *array, size_t n, size_t k)
{
    size_t j;
    double v;

    v = array[k];
    while (k <= n / 2) {
        j = k + k;

        if (j < n && array[j] < array[j + 1])
            j++;
        if (v >= array[j])
            break;

        array[k] = array[j];
        k = j;
    }

    array[k] = v;
}

/* *************************************************************** */
/* ****** heapsort for int arrays of size n ********************** */
/* *************************************************************** */
void heapsort_int(int *array, size_t n)
{
    ssize_t k;
    int t;

    --n;

    for (k = n / 2; k >= 0; k--)
        downheap_int(array, n, k);

    while (n > 0) {
        t = array[0];
        array[0] = array[n];
        array[n] = t;
        downheap_int(array, --n, 0);
    }
    return;
}

/* *************************************************************** */
/* ****** heapsort for float arrays of size n ******************** */
/* *************************************************************** */
void heapsort_float(float *array, size_t n)
{
    ssize_t k;
    float t;

    --n;

    for (k = n / 2; k >= 0; k--)
        downheap_float(array, n, k);

    while (n > 0) {
        t = array[0];
        array[0] = array[n];
        array[n] = t;
        downheap_float(array, --n, 0);
    }
    return;
}

/* *************************************************************** */
/* ****** heapsort for double arrays of size n ******************* */
/* *************************************************************** */
void heapsort_double(double *array, size_t n)
{
    ssize_t k;
    double t;

    --n;

    for (k = n / 2; k >= 0; k--)
        downheap_double(array, n, k);

    while (n > 0) {
        t = array[0];
        array[0] = array[n];
        array[n] = t;
        downheap_double(array, --n, 0);
    }
    return;
}

/* *************************************************************** */
/* ****** selection of single positions, without a full sort ***** */
/* *************************************************************** */

/* select_int(), select_float() and select_double() leave at each index in pos
 * the value that sorting the whole array would put there. The other values are
 * only partly ordered. pos must be in ascending order. */
#define DEFINE_SELECT(TYPE, NAME)                                              \
    static void select_range_##NAME(TYPE *array, ssize_t lo, ssize_t hi,       \
                                    const size_t *pos, size_t n_pos,           \
                                    int depth)                                 \
    {                                                                          \
        while (n_pos > 0 && lo < hi) {                                         \
            /* Too many splits: sort the rest to avoid quadratic time. */      \
            if (depth-- == 0) {                                                \
                heapsort_##NAME(array + lo, hi - lo + 1);                      \
                return;                                                        \
            }                                                                  \
                                                                               \
            /* The pivot is the median of the first, middle, and last value.   \
             */                                                                \
            TYPE a = array[lo], b = array[lo + (hi - lo) / 2], c = array[hi];  \
            TYPE pivot = a < b ? (b < c ? b : (a < c ? c : a))                 \
                               : (a < c ? a : (b < c ? c : b));                \
            ssize_t i = lo, j = hi;                                            \
                                                                               \
            while (i <= j) {                                                   \
                while (array[i] < pivot)                                       \
                    i++;                                                       \
                while (array[j] > pivot)                                       \
                    j--;                                                       \
                if (i <= j) {                                                  \
                    TYPE t = array[i];                                         \
                    array[i++] = array[j];                                     \
                    array[j--] = t;                                            \
                }                                                              \
            }                                                                  \
                                                                               \
            /* Continue only in the parts that contain a position. */          \
            size_t n_left = 0, n_skip;                                         \
            while (n_left < n_pos && (ssize_t)pos[n_left] <= j)                \
                n_left++;                                                      \
            n_skip = n_left;                                                   \
            while (n_skip < n_pos && (ssize_t)pos[n_skip] < i)                 \
                n_skip++;                                                      \
            select_range_##NAME(array, lo, j, pos, n_left, depth);             \
            pos += n_skip;                                                     \
            n_pos -= n_skip;                                                   \
            lo = i;                                                            \
        }                                                                      \
    }                                                                          \
                                                                               \
    void select_##NAME(TYPE *array, size_t n, const size_t *pos, size_t n_pos) \
    {                                                                          \
        int depth = 0;                                                         \
                                                                               \
        for (size_t i = n; i > 0; i /= 2)                                      \
            depth += 2;                                                        \
        select_range_##NAME(array, 0, (ssize_t)n - 1, pos, n_pos, depth);      \
    }

DEFINE_SELECT(int, int)
DEFINE_SELECT(float, float)
DEFINE_SELECT(double, double)
