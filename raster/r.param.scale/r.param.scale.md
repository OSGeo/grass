## DESCRIPTION

*r.param.scale* extracts terrain parameters from a digital elevation
model. Uses a multi-scale approach by fitting a bivariate quadratic
polynomial to a given window size using least squares.

The module calculates the following parameters (terminology is from
Wood, 1996 with related terminology used in other GRASS modules listed
in brackets):

- *elev*: Generalised elevation value (for resampling purposes at
  different scale)
- *slope*: Magnitude of maximum gradient (steepest slope angle)
- *aspect*: Direction of maximum gradient (steepest slope direction=flow
  direction)
- *profc*: profile curvature (curvature intersecting with the plane
  defined by *Z* axis and maximum gradient direction). Positive values
  describe convex profile curvature, negative values concave profile
  curvature.
- *planc*: plan curvature (horizontal curvature, intersecting with the
  *XY* plane)
- *longc*: longitudinal curvature (profile curvature intersecting with
  the plane defined by the surface normal and maximum gradient
  direction)
- *crosc*: cross-sectional curvature (tangential curvature intersecting
  with the plane defined by the surface normal and a tangent to the
  contour - perpendicular to maximum gradient direction)
- *maxic*: maximum curvature (can be in any direction)
- *minic*: minimum curvature (in direction perpendicular to the
  direction of of maximum curvature)
- *feature*: Morphometric features: peaks, ridges, passes, channels,
  pits and planes

## NOTES

In *r.param.scale* the direction of maximum gradient (considered
downslope) is stored as (West is 0 degree, East is +/- 180 degree):

- 0..+180 degree from West to North to East
- 0..-180 degree from West to South to East

Note that the aspect map is calculated differently from
*[r.slope.aspect](r.slope.aspect.md)*.

### Performance

*r.param.scale* fits the surface for bands of rows in parallel. Large
windows gain the most from threads, and a small window can be slower
with a few threads than with one. With more than 16 threads, the run
time jumps between neighboring thread counts, and which counts are fast
depends on the machine. Each thread holds one window of input rows. The
**memory** option limits all row buffers together, and the rest of it
goes to rows of output (`memory=0` uses the minimum).

![Run time, speedup, and memory of r.param.scale by number of threads. For
a 19×19 window, one thread takes 16 seconds and 16 threads take 3.1
seconds, 5 times faster. For a 3×3 window, 16 threads give 1.9 times the
speed of one. Memory with 16 threads is 208 to 219 MB.](r_param_scale_benchmark_threads.png)

**Larger windows gain more from threads, 5 times with 16 threads for a
19×19 window.**
*Run time, speedup, and peak memory of slope (`method=slope`) in 3×3,
9×9, and 19×19 windows on the North Carolina sample elevation (10 m)
interpolated to 3 m (23 million cells). The gray bars show the
uncompressed size of the input and the output. Median of 12 runs on
three nodes with 2× Intel Xeon Platinum 8462Y+ (64 cores). The lines end
at 16 threads because above that the run time depended on the exact
thread count.*

How to choose **nprocs** and other options for large data is described
in [Performance and large data processing](performance_large_data.md).

## EXAMPLE

The next commands will create a geomorphological map of the Spearfish
sample dataset region:

```sh
g.region raster=elevation.10m -p
r.param.scale in=elevation.10m output=morphology method=feature size=9
```

![r.param.scale example](r_param_scale_morph.jpg)  
*Figure: Geomorphological map of a subregion
in the Spearfish (SD) area*

## TODO

Fix bug when \`constrain through central cell' option selected. Create
color tables for all output files (presently only on features).

## REFERENCES

- Wood, J. (1996): The Geomorphological characterisation of Digital
  Elevation Models. Diss., Department of Geography, University of
  Leicester, U.K  
  online at: <http://hdl.handle.net/2381/34503>
- Java Code in
  [LandSerf](http://www.geog.le.ac.uk/jwo/research/LandSerf) that
  implements the same procedure

## SEE ALSO

*[r.geomorphon](r.geomorphon.md), [r.slope.aspect](r.slope.aspect.md)*

## AUTHORS

[Jo Wood](MAILTO:jwo@le.ac.uk) - [ASSIST's
home](http://www.geog.le.ac.uk/assist/index.html)

Update to FP 3/2002: L. Potrich, M. Neteler, S. Menegon (ITC-irst)
