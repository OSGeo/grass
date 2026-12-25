## DESCRIPTION

*r.resamp.stats* fills a grid cell (raster) matrix with aggregated
values generated from a set of input layer data points.

Without the *-w* switch, the aggregate is computed over all of the input
cells whose centers lie within the output cell.

With the *-w* switch, the aggregate uses the values from all input cells
which intersect the output cell, weighted according to the proportion of
the source cell which lies inside the output cell. This is slower, but
produces a more accurate result.

## NOTES

Resampling modules (*r.resample, r.resamp.stats, r.resamp.interp,
r.resamp.rst*) resample the map to match the current region settings.

The notion of weighting doesn't make any sense for the min and max
aggregates. However, the *-w* flag still has significance in that, when
multiple destination cells overlap a source cell, the source cell is
included in the calculation of all of the destination cells.

### PERFORMANCE

*r.resamp.stats* aggregates chunks of output rows in parallel. The
median, which computes more for each output cell than the average, gains
the most from threads. Each thread keeps its own input rows, so memory
grows with threads, from 26 MB on one thread to 239 MB on 32. The
**memory** option does not limit these rows.

![Run time, speedup, and memory of r.resamp.stats by number of threads.
The median takes 10 seconds on one thread and 0.68 seconds on
32 threads. The average takes 3.1 seconds on one thread. 8 threads give
4.4 to 5.1 times the speed of one.](r_resamp_stats_benchmark_threads.png)

**The median gains the most from threads, 15 times faster with
32 threads.**
*Run time, speedup, and peak memory of three methods (average, weighted
average with `-w`, and median) aggregating the North Carolina sample
elevation (10 m, interpolated to 3 m and resampled to 0.75 m, 360
million cells) to 30 m. The gray bars show the uncompressed size of the
input. Median of 3 runs on a node with 2× Intel Xeon Platinum 8462Y+
(64 cores), with the data on an SSD. The lines end at 32 threads. With
64, the gain depended on the storage and was at most 17% more.*

How to choose **nprocs** and other options for large data is described
in [Performance and large data processing](performance_large_data.md).

## EXAMPLE

Resample elevation raster map to a lower resolution (from 6m to 20m;
North Carolina sample dataset):

```sh
g.region raster=el_D782_6m -p
g.region res=20 -ap
# from 6m to 20m: weighted resampling -w
r.resamp.stats -w input=el_D782_6m output=el_D782_20m
```

![GRASS r.resamp.stats result (subset)](r_resamp_stats_6m_20m.png)  
*Resampling of 6m DEM (left) to 20m DEM (right) with weighted resampling
(subset)*

## SEE ALSO

*[g.region](g.region.md), [r.resample](r.resample.md),
[r.resamp.rst](r.resamp.rst.md), [r.resamp.filter](r.resamp.filter.md),
[r.resamp.interp](r.resamp.interp.md), [r.neighbors](r.neighbors.md)*

Overview: [Interpolation and
Resampling](https://grasswiki.osgeo.org/wiki/Interpolation) in GRASS

Examples how statistical functions are applied can be found in the
[r.neighbors](r.neighbors.md) module documentation.

## AUTHOR

Glynn Clements
