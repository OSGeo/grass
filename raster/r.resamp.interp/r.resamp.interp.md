## DESCRIPTION

*r.resamp.interp* resamples an input raster map by interpolating between
the neighboring cells via a selectable resampling algorithm. All cells
present in the neighborhood of the input raster cell must be non-null to
generate a non-null cell in the output raster map. A choice of four
interpolation methods is available; each uses the weighted values of a
different number of adjacent cells in the input map to determine the
value of each cell in the output map as follows:

- nearest neighbour (1 cell)
- bilinear (4 cells)
- bicubic (16 cells)
- lanczos (25 cells)

This module is intended for reinterpolation of continuous data to a
different resolution rather than for interpolation from scattered data
(use the *v.surf.\** modules for that purpose).

## NOTES

Resampling modules (*r.resample, r.resamp.stats, r.resamp.interp,
r.resamp.rst*) resample the map to match the current region settings.

Note that for bilinear, bicubic and lanczos interpolation, cells of the
output raster that cannot be bounded by the appropriate number of input
cell centers are set to NULL (NULL propagation). This could occur due to
the input cells being outside the current region, being NULL or masked.

For longitude-latitude coordinate reference systems, the interpolation
algorithm is based on degree fractions, not on the absolute distances
between cell centers. Any attempt to implement the latter would violate
the integrity of the interpolation method.

### PERFORMANCE

*r.resamp.interp* computes blocks of output rows in parallel. Methods that
compute more per cell, such as lanczos, gain the most. The **memory**
option sets the size of the buffers, and `memory=0` uses the minimum.

![Run time, speedup, and memory of r.resamp.interp by number of threads.
For the lanczos, one thread takes 20 seconds and 24 threads take 5.3
seconds, 3.8 times faster. For the bilinear, 1.3 times faster at
24 threads. For the bicubic, 1.7 times faster at 24 threads. Peak memory
is up to 338 MB.](r_resamp_interp_benchmark_threads.png)

**Lanczos gains most from threads, 3.8 times faster with 24 threads.**
*Run time, speedup, and peak memory of bilinear, bicubic, and lanczos
interpolation of the North Carolina sample elevation (10 m, interpolated
to 3 m) to 1.5 m (90 million output cells). The gray bars show the
uncompressed size of the output. Median of 3 runs on a node with 2× AMD
EPYC 9654 (192 cores), with the data on an SSD. The lines end at
24 threads, where the speedup levels off.*

How to choose **nprocs** and other options for large data is described
in [Performance and large data processing](performance_large_data.md).

## EXAMPLE

Resample elevation raster map to a higher resolution (from 500m to 250m;
North Carolina sample dataset):

```sh
g.region raster=elev_state_500m -p
g.region res=250 -ap
r.resamp.interp input=elev_state_500m output=elev_state_250m \
                method=bilinear
```

![Original 500m resolution elevation
map](r_resamp_interp_orig_500m.png)  
Original 500m resolution elevation map

![Resampled 250m resolution elevation
map](r_resamp_interp_new_250m.png)  
Resampled (bilinear) 250m resolution elevation map

## SEE ALSO

*[g.region](g.region.md), [r.resample](r.resample.md),
[r.resamp.filter](r.resamp.filter.md), [r.resamp.rst](r.resamp.rst.md),
[r.resamp.stats](r.resamp.stats.md)*

Overview: [Interpolation and
Resampling](https://grasswiki.osgeo.org/wiki/Interpolation) in GRASS

## AUTHOR

Glynn Clements
