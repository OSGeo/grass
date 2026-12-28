#include <errno.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include <grass/gis.h>
#include <grass/glocale.h>
#include <grass/raster.h>

/* Find a coordinate in the row-major list, returning count if absent. */
static size_t find_cell(const int *cells, size_t count, int row, int col)
{
    size_t low = 0, high = count;

    while (low < high) {
        size_t mid = low + (high - low) / 2;
        int r = cells[3 * mid], c = cells[3 * mid + 1];

        if (r < row || (r == row && c < col))
            low = mid + 1;
        else
            high = mid;
    }
    if (low < count && cells[3 * low] == row && cells[3 * low + 1] == col)
        return low;
    return count;
}

/* Construction supplies unique interior coordinates and zero initial labels. */
static int label_components(int *cells, int found)
{
    size_t count = (size_t)found / 3;
    size_t seed, top, *frontier;
    int flag = 0;

    if (count > SIZE_MAX / sizeof(*frontier))
        G_fatal_error(_("Too many unresolved cells"));
    frontier = G_malloc(count * sizeof(*frontier));
    for (seed = 0; seed < count; seed++) {
        if (cells[3 * seed + 2])
            continue;
        flag++;
        cells[3 * seed + 2] = flag;
        top = 0;
        frontier[top++] = seed;
        while (top) {
            size_t current = frontier[--top];
            int row = cells[3 * current], col = cells[3 * current + 1];
            int dr, dc;

            for (dr = -1; dr <= 1; dr++) {
                for (dc = -1; dc <= 1; dc++) {
                    size_t next;

                    if (dr == 0 && dc == 0)
                        continue;
                    next = find_cell(cells, count, row + dr, col + dc);
                    if (next == count || cells[3 * next + 2])
                        continue;
                    /* Mark before pushing so each cell is queued only once. */
                    cells[3 * next + 2] = flag;
                    frontier[top++] = next;
                }
            }
        }
    }
    G_free(frontier);
    return flag;
}

/* scan the direction file and construct a list of all cells with negative
 * values.  The list will contain the row and column of the cell and a space
 * to include the polygon number */

int dopolys(int fd, int fm, int nl, int ns)
{
    int cnt, i, j, found, flag;
    int bufsz, cellsz;
    int *cells;
    int *dir;

    bufsz = ns * sizeof(int);
    dir = (int *)G_calloc(ns, sizeof(int));
    cellsz = 3 * ns;
    cells = (int *)G_malloc(cellsz * sizeof(int));

    found = 0;

    if (lseek(fd, bufsz, SEEK_SET) == -1) {
        int err = errno;
        G_fatal_error(_("File read/write operation failed: %s (%d)"),
                      strerror(err), err);
    }
    for (i = 1; i < nl - 1; i += 1) {
        if (read(fd, dir, bufsz) < 0)
            G_fatal_error(_("File reading error in %s() %d:%s"), __func__,
                          errno, strerror(errno));
        for (j = 1; j < ns - 1; j += 1) {
            if (Rast_is_c_null_value(&dir[j]) || dir[j] >= 0)
                continue;
            cells[found++] = i;
            cells[found++] = j;
            cells[found++] = 0;

            if (found >= cellsz) {
                cellsz += 3 * ns;
                cells = (int *)G_realloc(cells, cellsz * sizeof(int));
            }
        }
    }
    if (found == 0) {
        G_free(cells);
        G_free(dir);
        return 0;
    }
    flag = label_components(cells, found);
    G_message(n_("Found %d unresolved area", "Found %d unresolved areas", flag),
              flag);

    /* Compose a new raster map to contain the resulting assignments */
    if (lseek(fm, 0, SEEK_SET) == -1) {
        int err = errno;
        G_fatal_error(_("File read/write operation failed: %s (%d)"),
                      strerror(err), err);
    }
    cnt = 0;
    for (i = 0; i < nl; i += 1) {
        for (j = 0; j < ns; j += 1)
            dir[j] = -1;
        while (cnt < found && cells[cnt] == i) {
            dir[cells[cnt + 1]] = cells[cnt + 2];
            cnt += 3;
        }
        if (write(fm, dir, bufsz) < 0)
            G_fatal_error(_("File writing error in %s() %d:%s"), __func__,
                          errno, strerror(errno));
    }

    G_free(cells);
    G_free(dir);

    return flag;
}
