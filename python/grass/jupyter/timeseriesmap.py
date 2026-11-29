# MODULE:    grass.jupyter.timeseriesmap
#
# AUTHOR(S): Caitlin Haedrich <caitlin DOT haedrich AT gmail>
#            Riya Saxena <29riyasaxena AT gmail>
#
# PURPOSE:   This module contains functions for visualizing raster and vector
#            space-time datasets in Jupyter Notebooks
#
# SPDX-FileCopyrightText: 2022-2024 Caitlin Haedrich
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later
"""Create and display visualizations for space-time datasets."""

from __future__ import annotations

from typing import TYPE_CHECKING

import grass.script as gs
from grass.tools import Tools

from .baseseriesmap import BaseSeriesMap
from .region import RegionManagerForTimeSeries

if TYPE_CHECKING:
    from collections.abc import Mapping


def fill_none_values(names: list[str | None]) -> list[str | None]:
    """Replace `None` values in array with previous item

    A leading `None` has no previous item and is left as is.
    """
    for i, name in enumerate(names):
        if name is None and i > 0:
            names[i] = names[i - 1]
    return names


def collect_layers(
    timeseries: str,
    element_type: str,
    fill_gaps: bool,
    env: Mapping[str, str] | None = None,
) -> tuple[list[str | None], list[str | int]]:
    """Create lists of layer names and start_times for a
    space-time raster or vector dataset.

    For datasets with variable time steps, makes step regular with
    "gran" method for t.rast.list or t.vect.list then fills in
    missing layers with previous time step layer.

    :param str timeseries: name of space-time dataset
    :param str element_type: element type, "stvds" or "strds"
    :param bool fill_gaps: fill empty time steps with data from previous step
    :param env: environment of the session to query
    """
    tools = Tools(env=env)
    if element_type == "strds":
        result = tools.t_rast_list(method="gran", input=timeseries, format="json")
    elif element_type == "stvds":
        result = tools.t_vect_list(method="gran", input=timeseries, format="json")
    else:
        raise NameError(
            _("Dataset {} must be element type 'strds' or 'stvds'").format(timeseries)
        )
    # Get layer names and start time from json
    names: list[str | None] = [item["name"] for item in result["data"]]
    dates: list[str | int] = [item["start_time"] for item in result["data"]]

    # For datasets with variable time steps, fill in gaps with
    # previous time step value, if fill_gaps==True.
    if fill_gaps:
        names = fill_none_values(names)

    return names, dates


def check_timeseries_exists(
    timeseries: str, element_type: str, env: Mapping[str, str] | None = None
) -> None:
    """Check that timeseries is time space dataset

    :param str timeseries: name of space-time dataset
    :param str element_type: element type, "stvds" or "strds"
    :param env: environment of the session to query
    """
    test = gs.read_command(
        "t.list", type=element_type, where=f"name='{timeseries}'", env=env
    )
    if not test:
        raise NameError(
            _("Could not find space time dataset named {} of type {}").format(
                timeseries, element_type
            )
        )


class TimeSeriesMap(BaseSeriesMap):
    """Creates visualizations of time-space raster and vector datasets in Jupyter
    Notebooks.

    :Basic usage:
      .. code-block:: pycon

        >>> img = TimeSeriesMap("series_name")
        >>> img.d_legend()  # Add legend
        >>> img.show()  # Create TimeSlider
        >>> img.save("image.gif")

    This class of grass.jupyter is experimental and under development. The API can
    change at anytime.
    """

    # pylint: disable=too-many-instance-attributes
    # Need more attributes to build timeseriesmap visuals
    # pylint: disable=duplicate-code

    def __init__(
        self,
        width: int | None = None,
        height: int | None = None,
        env: Mapping[str, str] | None = None,
        use_region: bool = False,
        saved_region: str | None = None,
    ) -> None:
        """Creates an instance of the TimeSeriesMap visualizations class.

        :param int width: width of map in pixels
        :param int height: height of map in pixels
        :param env: environment
        :param use_region: if True, use either current or provided saved region,
                          else derive region from rendered layers
        :param saved_region: if name of saved_region is provided,
                            this region is then used for rendering
        """
        super().__init__(width, height, env)

        self._element_type: str | None = None
        self._fill_gaps: bool = False
        self._layers: list[str | None] = []
        self._date_layer_dict: dict[str | int, str | None] = {}
        self._slider_description: str = _("Date/Time")
        self._baseseries: str | None = None

        # Handle Regions
        self._region_manager = RegionManagerForTimeSeries(
            use_region, saved_region, self._env
        )

    def add_raster_series(
        self, baseseries: str, fill_gaps: bool = False, **kwargs
    ) -> None:
        """
        :param str baseseries: name of space-time dataset
        :param bool fill_gaps: fill empty time steps with data from previous step
        """
        if self._baseseries_added and self._baseseries != baseseries:
            msg = "Cannot add more than one space time dataset"
            raise AttributeError(msg)
        self._element_type = "strds"
        check_timeseries_exists(baseseries, self._element_type, env=self._env)
        self._baseseries = baseseries
        self._fill_gaps = fill_gaps
        self._baseseries_added = True

        # create list of layers to render and date/times
        self._layers, self._labels = collect_layers(
            self._baseseries, self._element_type, self._fill_gaps, env=self._env
        )
        for raster in self._layers:
            kwargs["map"] = raster
            if raster is None:
                self._calls.append([(None, None)])
            else:
                self._calls.append([("d.rast", kwargs.copy())])
        self._date_layer_dict = {
            self._labels[i]: self._layers[i] for i in range(len(self._labels))
        }
        # Update Region
        self._region_manager.set_region_from_timeseries(self._baseseries)
        self._indices = self._labels

    def add_vector_series(
        self, baseseries: str, fill_gaps: bool = False, **kwargs
    ) -> None:
        """
        :param str baseseries: name of space-time dataset
        :param bool fill_gaps: fill empty time steps with data from previous step
        """
        if self._baseseries_added and self._baseseries != baseseries:
            msg = "Cannot add more than one space time dataset"
            raise AttributeError(msg)
        self._element_type = "stvds"
        check_timeseries_exists(baseseries, self._element_type, env=self._env)
        self._baseseries = baseseries
        self._fill_gaps = fill_gaps
        self._baseseries_added = True

        # create list of layers to render and date/times
        self._layers, self._labels = collect_layers(
            self._baseseries, self._element_type, self._fill_gaps, env=self._env
        )
        for vector in self._layers:
            kwargs["map"] = vector
            if vector is None:
                self._calls.append([(None, None)])
            else:
                self._calls.append([("d.vect", kwargs.copy())])
        self._date_layer_dict = {
            self._labels[i]: self._layers[i] for i in range(len(self._labels))
        }
        # Update Region
        self._region_manager.set_region_from_timeseries(
            self._baseseries, element_type="stvds"
        )
        self._indices = self._labels

    def d_legend(self, **kwargs) -> None:
        """Display legend.

        Wraps d.legend and uses same keyword arguments. Without the *raster*
        argument, the legend covers the value range of the added raster series.
        """
        if "raster" in kwargs and not self._baseseries_added:
            self._base_layer_calls.append(("d.legend", kwargs))
        elif "raster" in kwargs:
            for i in range(len(self._layers)):
                self._calls[i].append(("d.legend", kwargs))
        else:
            info = gs.parse_command(
                "t.info", input=self._baseseries, flags="g", env=self._env
            )
            for i in range(len(self._layers)):
                self._calls[i].append(
                    (
                        "d.legend",
                        dict(
                            raster=self._layers[0],
                            range=f"{info['min_min']},{info['max_max']}",
                            **kwargs,
                        ),
                    )
                )
