# MODULE:    grass.jupyter.seriesmap
#
# AUTHOR(S): Caitlin Haedrich <caitlin DOT haedrich AT gmail>
#            Riya Saxena <29riyasaxena AT gmail>
#
# PURPOSE:   This module contains functions for visualizing series of rasters in
#            Jupyter Notebooks
#
# SPDX-FileCopyrightText: 2022-2024 Caitlin Haedrich
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later
"""Create and display visualizations for a series of rasters."""

from __future__ import annotations

from typing import TYPE_CHECKING

from grass.grassdb.data import map_exists

from .baseseriesmap import BaseSeriesMap
from .region import RegionManagerForSeries

if TYPE_CHECKING:
    from collections.abc import Mapping


class SeriesMap(BaseSeriesMap):
    """Creates visualizations from a series of rasters or vectors in Jupyter
    Notebooks.

    :Basic usage:
      .. code-block:: pycon

        >>> series = gj.SeriesMap(height=500)
        >>> series.add_rasters(["elevation_shade", "geology", "soils"])
        >>> series.add_vectors(["streams", "streets", "viewpoints"])
        >>> series.d_barscale()
        >>> series.show()  # Create Slider
        >>> series.save("image.gif")

    This class of grass.jupyter is experimental and under development. The API can
    change at anytime.
    """

    # pylint: disable=too-many-instance-attributes
    # pylint: disable=duplicate-code

    def __init__(
        self,
        width: int | None = None,
        height: int | None = None,
        env: Mapping[str, str] | None = None,
        use_region: bool = False,
        saved_region: str | None = None,
    ) -> None:
        """Creates an instance of the SeriesMap visualizations class.

        :param int width: width of map in pixels
        :param int height: height of map in pixels
        :param Mapping[str, str] env: environment
        :param use_region: if True, use either current or provided saved region,
                          else derive region from rendered layers
        :param saved_region: if name of saved_region is provided,
                            this region is then used for rendering
        """
        super().__init__(width, height, env)

        self._layer_count = 0

        # Handle Regions
        self._region_manager = RegionManagerForSeries(
            use_region=use_region,
            saved_region=saved_region,
            width=width,
            height=height,
            env=self._env,
        )

    def add_rasters(self, rasters: list[str], **kwargs) -> None:
        """
        :param list rasters: list of raster layers to add to SeriesMap
        """
        for raster in rasters:
            if not map_exists(name=raster, element="raster"):
                raise NameError(_("Could not find a raster named {}").format(raster))
        # Update region to rasters if not use_region or saved_region
        self._region_manager.set_region_from_rasters(rasters)
        if self._baseseries_added:
            if self._layer_count != len(rasters):
                msg = _("Number of rasters in series must match")
                raise RuntimeError(msg)
            for i in range(self._layer_count):
                kwargs["map"] = rasters[i]
                self._calls[i].append(("d.rast", kwargs.copy()))
        else:
            self._layer_count = len(rasters)
            for raster in rasters:
                kwargs["map"] = raster
                self._calls.append([("d.rast", kwargs.copy())])
            self._baseseries_added = True
        if not self._labels:
            self._labels = rasters
        self._layers_rendered = False
        self._indices = list(range(len(self._labels)))

    def add_vectors(self, vectors: list[str], **kwargs) -> None:
        """
        :param list vectors: list of vector layers to add to SeriesMap
        """
        for vector in vectors:
            if not map_exists(name=vector, element="vector"):
                raise NameError(_("Could not find a vector named {}").format(vector))
        # Update region extent to vectors if not use_region or saved_region
        self._region_manager.set_region_from_vectors(vectors)
        if self._baseseries_added:
            if self._layer_count != len(vectors):
                msg = _("Number of vectors in series must match")
                raise RuntimeError(msg)
            for i in range(self._layer_count):
                kwargs["map"] = vectors[i]
                self._calls[i].append(("d.vect", kwargs.copy()))
        else:
            self._layer_count = len(vectors)
            for vector in vectors:
                kwargs["map"] = vector
                self._calls.append([("d.vect", kwargs.copy())])
            self._baseseries_added = True
        if not self._labels:
            self._labels = vectors
        self._layers_rendered = False
        self._indices = list(range(len(self._labels)))

    def add_names(self, names: list[str]) -> None:
        """Add list of names associated with layers.
        Default will be names of first series added."""
        if self._layer_count != len(names):
            msg = _("Number of names must match number of added layers")
            raise RuntimeError(msg)
        self._labels = names
        self._indices = list(range(self._layer_count))
