#
# AUTHOR(S): Caitlin Haedrich <caitlin DOT haedrich AT gmail>
#            Anna Petrasova <kratochanna AT gmail>
#            Riya Saxena <29riyasaxena AT gmail>
#
# PURPOSE:   This module contains functions for interactive visualizations
#            in Jupyter Notebooks.
#
# SPDX-FileCopyrightText: 2021-2024 Caitlin Haedrich
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Interactive visualizations map with folium or ipyleaflet"""

import os
import base64
import functools
import json
from pathlib import Path

import grass.script as gs

from .reprojection_renderer import ReprojectionRenderer
from .legend import parse_colors, generate_legend_html

from .utils import (
    get_region_bounds_latlon,
    reproject_region,
    update_region,
    get_location_proj_string,
    save_vector,
    get_region,
    query_raster,
    query_vector,
    reproject_latlon,
)

# Without a referrer policy, the browser may omit the Referer header which
# OpenStreetMap requires, e.g., in the output frame of Google Colab. This is
# the default for tile layers in Leaflet 2.0 which neither backend bundles yet.
BASEMAP_REFERRER_POLICY = "strict-origin-when-cross-origin"


@functools.cache
def _ipyleaflet_tile_layer():
    """Return ipyleaflet TileLayer class with the Leaflet referrerPolicy option

    ipyleaflet does not expose the option, but its JavaScript side passes
    every trait tagged with o=True to Leaflet as an option.
    """
    import ipyleaflet  # pylint: disable=import-outside-toplevel
    from traitlets import Unicode  # pylint: disable=import-outside-toplevel

    class TileLayerWithReferrerPolicy(ipyleaflet.TileLayer):
        referrer_policy = Unicode(BASEMAP_REFERRER_POLICY).tag(sync=True, o=True)

    return TileLayerWithReferrerPolicy


def get_backend(interactive_map):
    """Identifies if interactive_map is of type folium.Map
    or ipyleaflet.Map. Returns "folium" or "ipyleaflet".
    """
    try:
        import folium  # pylint: disable=import-outside-toplevel
    except ImportError:
        return "ipyleaflet"
    isfolium = isinstance(interactive_map, folium.Map)
    if isfolium:
        return "folium"
    return "ipyleaflet"


class Layer:  # pylint: disable=too-few-public-methods
    """Base class for overlaing raster or vector layer
    on a folium or ipyleaflet map.
    """

    def __init__(
        self,
        name,
        title=None,
        use_region=False,
        saved_region=None,
        renderer=None,
        **kwargs,
    ):
        """Reproject GRASS raster, export to PNG, and compute bounding box.

        :param str name: layer name
        :param str title: title of layer to display in layer control legend
        :param bool use_region: use computational region of current mapset
        :param str saved_region: name of saved computation region
        :param renderer: instance of ReprojectionRenderer
        :param kwargs: keyword arguments passed to folium/ipyleaflet layer instance
        """
        self._name = name
        self._layer_kwargs = kwargs
        self._title = title
        if not self._title:
            self._title = self._name

        if not renderer:
            self._renderer = ReprojectionRenderer(
                use_region=use_region, saved_region=saved_region
            )
        else:
            self._renderer = renderer


class Raster(Layer):
    """Overlays rasters on a folium or ipyleaflet map.

    :Basic usage:
      .. code-block:: pycon

        >>> m = folium.Map()
        >>> gj.Raster("elevation", opacity=0.5).add_to(m)
        >>> m

        >>> m = ipyleaflet.Map()
        >>> gj.Raster("elevation", opacity=0.5).add_to(m)
        >>> m
    """

    def __init__(
        self,
        name,
        title=None,
        use_region=False,
        saved_region=None,
        renderer=None,
        **kwargs,
    ):
        """Reproject GRASS raster, export to PNG, and compute bounding box."""
        super().__init__(name, title, use_region, saved_region, renderer, **kwargs)
        # Render overlay
        # By doing this here instead of in add_to, we avoid rendering
        # twice if added to multiple maps. This mimics the behavior
        # folium.raster_layers.ImageOverlay()
        self._filename, self._bounds = self._renderer.render_raster(name)

    def add_to(self, interactive_map):
        """Add raster to map object which is an instance of either
        folium.Map or ipyleaflet.Map"""
        if get_backend(interactive_map) == "folium":
            import folium  # pylint: disable=import-outside-toplevel

            # Overlay image on folium map
            image = folium.raster_layers.ImageOverlay(
                image=self._filename,
                bounds=self._bounds,
                name=self._title,
                **self._layer_kwargs,
            )
            image.add_to(interactive_map)
        else:
            import ipyleaflet  # pylint: disable=import-outside-toplevel

            # ImageOverlays don't work well with local files,
            # they need relative address and behavior differs
            # for notebooks and jupyterlab
            data = base64.b64encode(Path(self._filename).read_bytes()).decode("ascii")
            url = "data:image/png;base64," + data
            image = ipyleaflet.ImageOverlay(
                url=url, bounds=self._bounds, name=self._title, **self._layer_kwargs
            )
            interactive_map.add(image)


# Vector style options and the Leaflet path options they become, which both
# backends pass to Leaflet. color, fill_color and width are named as in
# d.vect.
VECTOR_STYLE_OPTIONS = {
    "color": "color",
    "fill_color": "fillColor",
    "width": "weight",
    "opacity": "opacity",
    "fill_opacity": "fillOpacity",
}


def leaflet_color(value):
    """Convert a GRASS color to a color Leaflet understands

    GRASS color names and R:G:B triplets, as gs.parse_color reads them,
    become hex colors. Other values, such as hex colors or CSS color names,
    are returned unchanged.

    :param value: color as given by the user
    :return: hex color, or *value* unchanged
    """
    if not isinstance(value, str):
        return value
    message = _("Invalid color: {}").format(value)
    try:
        rgb = gs.parse_color(value)
    except ValueError as error:
        raise ValueError(message) from error
    if rgb is None:
        return value
    if not all(0 <= component <= 1 for component in rgb):
        raise ValueError(message)
    return "#{:02x}{:02x}{:02x}".format(*(round(c * 255) for c in rgb))


def vector_style(options):
    """Translate GRASS vector style options to Leaflet path options

    Takes the recognized options out of *options* and returns them as a
    dictionary Leaflet understands. Options which are not about style are
    left in place, so what remains can go to the backend unchanged.

    :param dict options: keyword arguments given to a vector layer
    :return dict: Leaflet path options, empty if none were given
    """
    style = {}
    for name, leaflet_name in VECTOR_STYLE_OPTIONS.items():
        value = options.pop(name, None)
        # An option given as None counts as not given, as style=None and
        # style_function=None do.
        if value is not None:
            style[leaflet_name] = value
    for key in ("color", "fillColor"):
        if key in style:
            style[key] = leaflet_color(style[key])
    return style


class Vector(Layer):
    """Adds vectors to a folium or ipyleaflet map.

    :Basic usage:
      .. code-block:: pycon

        >>> m = folium.Map()
        >>> gj.Vector("roadsmajor").add_to(m)
        >>> m

        >>> m = ipyleaflet.Map()
        >>> gj.Vector("roadsmajor").add_to(m)
        >>> m
    """

    def __init__(
        self,
        name,
        title=None,
        use_region=False,
        saved_region=None,
        renderer=None,
        **kwargs,
    ):
        """Reproject GRASS vector and export to GeoJSON."""
        super().__init__(name, title, use_region, saved_region, renderer, **kwargs)
        self._filename = self._renderer.render_vector(name)

    def add_to(self, interactive_map):
        """Add vector to map"""
        # The two backends take styling differently, folium through a
        # callable and ipyleaflet through a dictionary, so the same options
        # are translated once here and handed to each in its own form.
        style = vector_style(self._layer_kwargs)
        # Passing style=None is how a caller asks for the backend default,
        # but ipyleaflet only accepts a dictionary.
        if self._layer_kwargs.get("style", {}) is None:
            del self._layer_kwargs["style"]
        given_style = {}
        if style:
            # The named options override the same keys of a style given
            # directly, as the opacity shim did before them.
            given_style = {
                key: value
                for key, value in self._layer_kwargs.pop("style", {}).items()
                if key not in style
            }
        if get_backend(interactive_map) == "folium":
            import folium  # pylint: disable=import-outside-toplevel

            if style:
                # A style keyword would replace folium's styler, so it is
                # merged here in ipyleaflet's order: named options, then
                # style_function, then the rest of the style.
                given = self._layer_kwargs.get("style_function")
                if given is None:
                    self._layer_kwargs["style_function"] = lambda _feature: {
                        **given_style,
                        **style,
                    }
                else:
                    self._layer_kwargs["style_function"] = lambda feature: {
                        **style,
                        **given(feature),
                        **given_style,
                    }
            folium.GeoJson(
                str(self._filename), name=self._title, **self._layer_kwargs
            ).add_to(interactive_map)
        else:
            import ipyleaflet  # pylint: disable=import-outside-toplevel

            with open(self._filename, encoding="utf-8") as file:
                data = json.load(file)
            if style:
                given = self._layer_kwargs.get("style_callback")
                if given is None:
                    self._layer_kwargs["style"] = {**given_style, **style}
                else:
                    # The layer style overrides style_callback in ipyleaflet,
                    # so the named options go under the callback instead.
                    self._layer_kwargs["style"] = given_style
                    # ipyleaflet accepts None from a callback as no style for
                    # that feature, so None adds nothing to the named options.
                    self._layer_kwargs["style_callback"] = lambda feature: {
                        **style,
                        **(given(feature) or {}),
                    }
            geo_json = ipyleaflet.GeoJSON(
                data=data, name=self._title, **self._layer_kwargs
            )
            interactive_map.add(geo_json)


class InteractiveMap:
    """This class creates interactive GRASS maps with folium or ipyleaflet.

    :Basic usage:
      .. code-block:: pycon

        >>> m = InteractiveMap()
        >>> m.add_vector("streams")
        >>> m.add_raster("elevation")
        >>> m.show()

    :Different basemap:
      .. code-block:: pycon

        >>> m = InteractiveMap(tiles="Esri.WorldImagery")

      The basemap is any tile provider from the xyzservices package, see
      https://xyzservices.readthedocs.io/en/stable/gallery.html for the list.
    """

    def __init__(
        self,
        width=400,
        height=400,
        tiles="Esri.WorldGrayCanvas",
        API_key=None,  # pylint: disable=invalid-name
        use_region=False,
        saved_region=None,
        map_backend=None,
    ):
        """Creates a blank folium/ipyleaflet map centered on g.region.

        If map_backend is not specified, InteractiveMap tries to import
        ipyleaflet first, then folium if it fails. The backend can be
        specified explicitly with valid values "folium" and "ipyleaflet" .

        The basemap is given by the tiles parameter as a name of a tile
        provider from the xyzservices package (e.g., "Esri.WorldGrayCanvas",
        "Esri.WorldImagery", "OpenStreetMap.Mapnik") or as an
        xyzservices.TileProvider object. The names work the same with both
        backends. See https://xyzservices.readthedocs.io/en/stable/gallery.html
        for the available providers. Providers which require an API key
        (e.g., "CartoDB.Positron") get it from the API_key parameter.
        With tiles=None, the map has no basemap.

        Raster and vector data are always reprojected to Pseudo-Mercator.
        With use_region=True or saved_region=myregion, the region extent
        is reprojected and the number of rows and columns of that region
        is kept the same. This region is then used for reprojection.
        By default, use_region is False, which results in the
        reprojection of the entire raster in its native resolution.
        The reprojected resolution is estimated with r.proj.
        Vector data are always reprojected without any clipping,
        i.e., region options don't do anything.

        :param int height: height in pixels of figure (default 400)
        :param int width: width in pixels of figure (default 400)
        :param tiles: name of a tile provider, xyzservices.TileProvider object,
                      or None for no basemap
        :param str API_key: API key for tile providers which require one
        :param bool use_region: use computational region of current mapset
        :param str saved_region: name of saved computation region
        :param str map_backend: "ipyleaflet" or "folium" or None
        """
        self._ipyleaflet = None
        self._folium = None
        self._ipywidgets = None

        def _import_folium(error):
            try:
                import folium  # pylint: disable=import-outside-toplevel

                return folium
            except ImportError:
                if error:
                    raise
                return None

        def _import_ipyleaflet(error):
            try:
                import ipyleaflet  # pylint: disable=import-outside-toplevel

                return ipyleaflet
            except ImportError:
                if error:
                    raise
                return None

        if not map_backend:
            self._ipyleaflet = _import_ipyleaflet(error=False)
            if not self._ipyleaflet:
                self._folium = _import_folium(error=False)
            if not (self._ipyleaflet or self._folium):
                raise ImportError(_("Neither ipyleaflet nor folium found."))
        elif map_backend == "folium":
            self._folium = _import_folium(error=True)

        elif map_backend == "ipyleaflet":
            self._ipyleaflet = _import_ipyleaflet(error=True)
        else:
            raise ValueError(_("Invalid map backend, use 'folium' or 'ipyleaflet'"))

        if self._ipyleaflet:
            import ipywidgets as widgets  # pylint: disable=import-outside-toplevel

            self._ipywidgets = widgets

        # Store height and width
        self.width = int(width)
        self.height = int(height)
        self._controllers = {}

        # Store vector and raster name
        self.raster_name = []
        self.vector_name = []

        # Store Region
        self.region = None

        basemap = None if tiles is None else self._basemap_layer(tiles, API_key)

        if self._ipyleaflet:
            layout = self._ipywidgets.Layout(width=f"{width}px", height=f"{height}px")
            # Without a basemap, the layers are given explicitly, otherwise the
            # map adds its default basemap.
            map_layers = {"layers": ()} if basemap is None else {"basemap": basemap}
            self.map = self._ipyleaflet.Map(
                layout=layout, scroll_wheel_zoom=True, **map_layers
            )
        else:
            self.map = self._folium.Map(
                width=self.width, height=self.height, tiles=basemap
            )
        # Set LayerControl default
        self.layer_control_object = None
        self.region_rectangle = None

        self._renderer = ReprojectionRenderer(
            use_region=use_region, saved_region=saved_region
        )

    def _basemap_layer(self, tiles, api_key):
        """Create the tile layer of the current backend from a tile provider

        :param tiles: name of a tile provider or xyzservices.TileProvider object
        :param api_key: API key for the provider or None
        """
        import xyzservices  # pylint: disable=import-outside-toplevel

        if isinstance(tiles, str):
            if tiles.lower() == "openstreetmap":
                # Short name accepted by folium, so it may be in use.
                tiles = "OpenStreetMap.Mapnik"
            tiles = xyzservices.providers.query_name(tiles)
        if tiles.requires_token():
            if not api_key:
                raise ValueError(
                    _(
                        "Tile provider <{}> requires an API key,"
                        " provide it with the API_key parameter"
                    ).format(tiles.name)
                )
            # The name of the key attribute differs between providers
            # (apikey, accessToken, ...); xyzservices marks it with a placeholder.
            key_attributes = [
                attribute
                for attribute, value in tiles.items()
                if isinstance(value, str) and "<insert your" in value
            ]
            tiles = tiles(**dict.fromkeys(key_attributes, api_key))
        elif api_key:
            gs.warning(
                _(
                    "Tile provider <{}> does not take an API key, ignoring it"
                    " (if it should take one, update the xyzservices package)"
                ).format(tiles.name)
            )
        # Providers stop at different zoom levels (Esri.WorldGrayCanvas at 16,
        # Leaflet assumes 18 when not specified) while GRASS data often needs
        # a closer look, so let the map zoom to level 20 and upscale the tiles
        # beyond the provider's own maximum.
        native_max_zoom = tiles.get("max_zoom", 18)
        max_zoom = max(native_max_zoom, 20)

        if self._ipyleaflet:
            return _ipyleaflet_tile_layer()(
                url=tiles.build_url(scale_factor="{r}"),
                attribution=tiles.get("html_attribution") or tiles.get("attribution"),
                name=tiles.name,
                min_zoom=tiles.get("min_zoom", 1),
                max_native_zoom=native_max_zoom,
                max_zoom=max_zoom,
            )
        return self._folium.TileLayer(
            # folium 0.15 takes max_zoom from the provider, not the parameter.
            tiles=tiles(max_zoom=max_zoom),
            max_native_zoom=native_max_zoom,
            max_zoom=max_zoom,
            referrer_policy=BASEMAP_REFERRER_POLICY,
        )

    def add_vector(self, name, title=None, **kwargs):
        """Imports vector into temporary WGS84 location, re-formats to a GeoJSON and
        adds to map.

        The style can be set with these options, which work the same with both
        backends:

        ``color``, ``fill_color``
            GRASS color name or R:G:B triplet, or any other color Leaflet
            understands, such as a hex color
        ``width``
            line width in pixels
        ``opacity``, ``fill_opacity``
            opacity between 0 and 1

        An option given as None is ignored. The options override the same
        keys in a ``style`` dictionary. A ``style_function`` (folium) or
        ``style_callback`` (ipyleaflet) is applied on top of them, so it can
        still change the style of single features. Other keys of a ``style``
        dictionary still win over those, as in ipyleaflet itself. Points are
        drawn as markers, which these options do not change.

        :Example:
          .. code-block:: pycon

            >>> m = InteractiveMap()
            >>> m.add_vector("roadsmajor", color="red", width=2)
            >>> m.add_vector(
            ...     "lakes", color="0:0:255", fill_color="cyan", fill_opacity=0.5
            ... )

        :param str name: name of vector to be added to map;
                         positional-only parameter
        :param str title: vector name for layer control
        :param kwargs: keyword arguments passed to GeoJSON overlay
        """
        self.vector_name.append(name)
        Vector(name, title=title, renderer=self._renderer, **kwargs).add_to(self.map)

    def add_raster(self, name, title=None, **kwargs):
        """Imports raster into temporary WGS84 location,
        exports as png and overlays on a map.

        Color table for the raster can be modified with `r.colors` before calling
        this function.

        .. note::
            This will only work if the raster is located in the current mapset.
            To change the color table of a raster located outside the current mapset,
            switch to that mapset with ``g.mapset``, modify the color table with ``r.color``
            then switch back to the initial mapset and run this function.

        :param str name: name of raster to add to display; positional-only parameter
        :param str title: raster name for layer control
        :param kwargs: keyword arguments passed to image overlay
        """
        self.raster_name.append(name)
        Raster(name, title=title, renderer=self._renderer, **kwargs).add_to(self.map)

    def add_legend(self, raster_name, title=None, position="bottomright", **kwargs):
        """Add a legend for a raster layer.

        This method generates a legend based on the raster's color table
        using r.colors.out. The legend is displayed as an HTML overlay
        on the map.

        :param str raster_name: Name of the raster map to create legend for
        :param str title: Title to display in the legend (defaults to raster name)
        :param str position: Position of the legend on the map
                            (e.g., "bottomright", "topleft")
        :param kwargs: Additional keyword arguments:
                      - max_items: Maximum number of items to display for
                                   continuous rasters (default: 12)
        """
        if title is None:
            title = raster_name

        max_items = kwargs.get("max_items", 12)

        # Parse color table
        parsed = parse_colors(raster_name)

        # Generate HTML
        legend_html = generate_legend_html(parsed, title=title, max_items=max_items)

        # Add to map based on backend
        if hasattr(self, "_folium") and self._folium:
            # For folium, use MacroElement with Jinja2 template
            from branca.element import (  # pylint: disable=import-outside-toplevel
                MacroElement,
            )
            from jinja2 import Template  # pylint: disable=import-outside-toplevel

            class LegendElement(MacroElement):
                """Custom legend element for folium maps."""

                def __init__(self, legend_html, legend_position):
                    super().__init__()
                    self._name = "Legend"
                    self.legend_html = legend_html

                    # Convert Leaflet position to CSS position
                    if legend_position == "topright":
                        self.css_position = "top: 10px; right: 10px;"
                    elif legend_position == "topleft":
                        self.css_position = "top: 10px; left: 10px;"
                    elif legend_position == "bottomleft":
                        self.css_position = "bottom: 10px; left: 10px;"
                    else:  # bottomright (default)
                        self.css_position = "bottom: 10px; right: 10px;"

                    self._template = Template(
                        """
                        {% macro html(this, kwargs) %}
                        <div id='maplegend' class='maplegend'
                            style='position: absolute; z-index: 9999;
                            background-color: rgba(255, 255, 255, 0.9);
                            border: 2px solid grey; border-radius: 6px;
                            padding: 10px; font-size: 14px;
                            {{ this.css_position }}'>
                        {{ this.legend_html | safe }}
                        </div>
                        {% endmacro %}
                        """
                    )

            legend = LegendElement(legend_html, position)
            self.map.get_root().add_child(legend)

        elif hasattr(self, "_ipyleaflet") and self._ipyleaflet:
            # For ipyleaflet, use WidgetControl
            legend_widget = self._ipywidgets.HTML(value=legend_html)
            legend_control = self._ipyleaflet.WidgetControl(
                widget=legend_widget, position=position
            )
            self.map.add(legend_control)

            # Force frontend refresh to ensure legend appears
            try:
                self.map.controls = tuple(self.map.controls)
            except Exception:
                pass

    def add_layer_control(self, **kwargs):
        """Add layer control to display.

        A Layer Control is added by default. Call this function to customize
        layer control object. Accepts keyword arguments to be passed to leaflet
        layer control object
        """

        if self._folium:
            self.layer_control_object = self._folium.LayerControl(**kwargs)
        else:
            self.layer_control_object = self._ipyleaflet.LayersControl(**kwargs)

    def setup_drawing_interface(self):
        """Sets up the drawing interface for users
        to interactively draw and manage geometries on the map.

        This includes creating a toggle button to activate the drawing mode, and
        instantiating an InteractiveDrawController to handle the drawing functionality.
        """
        return self._create_toggle_button(
            icon="pencil",
            tooltip=_("Click to draw geometries"),
            controller_class=InteractiveDrawController,
        )

    def setup_computational_region_interface(self):
        """Sets up the interface for users to draw and
        modify the computational region on the map.

        This includes creating a toggle button to activate the
        region editing mode, and instantiating an InteractiveRegionController to
        handle the region selection and modification functionality.
        """
        return self._create_toggle_button(
            icon="square-o",
            tooltip=_("Click to show and edit computational region"),
            controller_class=InteractiveRegionController,
        )

    def setup_query_interface(self):
        """Sets up the query button interface.

        This includes creating a toggle button to activate the
        query mode, and instantiating an InteractiveQueryController to
        handle the user query.
        """
        return self._create_toggle_button(
            icon="info",
            tooltip=_("Click to query raster and vector maps"),
            controller_class=InteractiveQueryController,
        )

    def _create_toggle_button(self, icon, tooltip, controller_class):
        button = self._ipywidgets.ToggleButton(
            icon=icon,
            value=False,
            tooltip=tooltip,
            description="",
            # layout=self._ipywidgets.Layout(
            #     width="43px", margin="0px", #border="2px solid darkgrey"
            # ),
        )
        controller = controller_class(
            map_object=self.map,
            ipyleaflet=self._ipyleaflet,
            ipywidgets=self._ipywidgets,
            toggle_button=button,
            rasters=self.raster_name,
            vectors=self.vector_name,
            width=self.width,
        )
        self._controllers[button] = controller
        button.observe(self._toggle_mode, names="value")
        return button

    def _toggle_mode(self, change):
        if change["new"]:
            for button, controller in self._controllers.items():
                if button is not change["owner"]:
                    button.value = False
                    controller.deactivate()
            self._controllers[change["owner"]].activate()
        else:
            self._controllers[change["owner"]].deactivate()

    def show(self):
        """This function returns a folium figure or ipyleaflet map object
        with a GRASS raster and/or vector overlaid on a basemap.

        If map has layer control enabled, additional layers cannot be
        added after calling show()."""
        if self._ipyleaflet:
            toggle_buttons = [
                self.setup_query_interface(),
                self.setup_computational_region_interface(),
                self.setup_drawing_interface(),
            ]
            button_box = self._ipywidgets.HBox(
                toggle_buttons, layout=self._ipywidgets.Layout(width="150px")
            )
            self.map.add(
                self._ipyleaflet.WidgetControl(widget=button_box, position="topright")
            )

        self.map.fit_bounds(self._renderer.get_bbox())

        if not self.layer_control_object:
            self.add_layer_control()

        # folium
        if self._folium:
            self.map.add_child(self.layer_control_object)
            fig = self._folium.Figure(width=self.width, height=self.height)
            fig.add_child(self.map)

            return fig

        # ipyleaflet
        self.map.add(self.layer_control_object)
        return self.map

    def save(self, filename):
        """Save map as an html map.

        :param str filename: name of html file
        """
        self.map.save(filename)


class InteractiveRegionController:
    """A controller for interactive region selection on a map.

    Attributes:
        map: The map object.
        region_rectangle: The rectangle representing the selected region.
        _ipyleaflet: The ipyleaflet module.
        _ipywidgets: The ipywidgets module.
        save_button: The button to save the selected region.
        bottom_output_widget: The output widget to display the selected region.
        changed_region (dict): The dictionary to store the changed region.
    """

    def __init__(self, map_object, ipyleaflet, ipywidgets, **kwargs):  # pylint: disable=unused-argument
        """Initializes the InteractiveRegionController.

        :param map_object: The map object.
        :param ipyleaflet: The ipyleaflet module.
        :param ipywidgets: The ipywidgets module.
        """
        self.map = map_object
        self.region_rectangle = None
        self._ipyleaflet = ipyleaflet
        self._ipywidgets = ipywidgets

        self.save_button = self._ipywidgets.Button(
            description="Update region",
            tooltip="Click to update region",
            disabled=True,
        )
        self.bottom_output_widget = self._ipywidgets.Output(
            layout={
                "width": "100%",
                "max_height": "300px",
                "overflow": "auto",
                "display": "none",
            }
        )
        self.changed_region = {}
        self.save_button_control = None
        self.save_button.on_click(self._save_region)

        output_control = self._ipyleaflet.WidgetControl(
            widget=self.bottom_output_widget, position="bottomleft"
        )
        self.map.add(output_control)

    def _update_output(self, region):
        """Updates the output widget with the selected region.

        :param dict region: The selected region.
        """
        with self.bottom_output_widget:
            self.bottom_output_widget.clear_output()
            print(
                _(
                    "Region changed to: n={north}, s={south}, e={east}, w={west} "
                    "nsres={nsres} ewres={ewres}"
                ).format(**region)
            )

    def _on_rectangle_change(self, value):
        """Handles the change event of the rectangle.

        :param dict value: The changed value.
        """
        self.save_button.disabled = False
        self.bottom_output_widget.layout.display = "none"
        latlon_bounds = value["new"][0]
        self.changed_region["north"] = latlon_bounds[2]["lat"]
        self.changed_region["south"] = latlon_bounds[0]["lat"]
        self.changed_region["east"] = latlon_bounds[2]["lng"]
        self.changed_region["west"] = latlon_bounds[0]["lng"]

    def activate(self):
        """Activates the interactive region selection."""
        region_bounds = get_region_bounds_latlon()
        self.region_rectangle = self._ipyleaflet.Rectangle(
            bounds=region_bounds,
            color="red",
            fill_opacity=0,
            opacity=0.5,
            draggable=True,
            transform=True,
            rotation=False,
            name="Computational region",
        )
        self.region_rectangle.observe(self._on_rectangle_change, names="locations")
        self.map.fit_bounds(region_bounds)
        self.map.add(self.region_rectangle)

        self.save_button_control = self._ipyleaflet.WidgetControl(
            widget=self.save_button, position="topright"
        )
        self.map.add(self.save_button_control)

    def deactivate(self):
        """Deactivates the interactive region selection."""
        if self.region_rectangle:
            self.region_rectangle.transform = False
            self.map.remove(self.region_rectangle)
            self.region_rectangle = None

        if (
            hasattr(self, "save_button_control")
            and self.save_button_control in self.map.controls
        ):
            self.map.remove(self.save_button_control)

        self.save_button.disabled = True
        self.bottom_output_widget.layout.display = "none"

    def _save_region(self, _change):
        """Saves the selected region.

        :param _change:Not used.
        """
        from_proj = "+proj=longlat +datum=WGS84 +no_defs"
        to_proj = get_location_proj_string()
        reprojected_region = reproject_region(self.changed_region, from_proj, to_proj)
        new = update_region(reprojected_region)
        self.bottom_output_widget.layout.display = "block"
        self._update_output(new)


class InteractiveDrawController:
    """A controller for interactive drawing on a map.

    Attributes:
        map: The map object.
        _ipyleaflet: The ipyleaflet module.
        draw_control: The draw control.
        drawn_geometries: The list of drawn geometries.
        self.vector_layers: List of vector layers
        geo_json_layers: The dictionary of GeoJSON layers.
        save_button_control: The save button control.
        toggle_button: The toggle button activating/deactivating drawing.
    """

    def __init__(
        self, map_object, ipyleaflet, ipywidgets, toggle_button, vectors, **kwargs
    ):  # pylint: disable=unused-argument
        """Initializes the InteractiveDrawController.

        :param map_object: The map object.
        :param ipyleaflet: The ipyleaflet module.
        :param ipywidgets: The ipywidgets module.
        :param toggle_button: The toggle button activating/deactivating drawing.
        :param vectors: List of vector layers.
        """
        self.map = map_object
        self._ipyleaflet = ipyleaflet
        self._ipywidgets = ipywidgets
        self.toggle_button = toggle_button
        self.vector_layers = vectors
        self.draw_control = self._ipyleaflet.DrawControl(edit=False, remove=False)
        self.drawn_geometries = []
        self.geo_json_layers = {}
        self.save_button_control = None

        self.name_input = self._ipywidgets.Text(
            description=_("New vector map name:"),
            style={"description_width": "initial"},
            layout=self._ipywidgets.Layout(width="80%", margin="1px 1px 1px 5px"),
        )

        self.save_button = self._ipywidgets.Button(
            description=_("Save"),
            layout=self._ipywidgets.Layout(width="20%", margin="1px 1px 1px 1px"),
        )

        self.save_button.on_click(self._save_geometries)

    def activate(self):
        """Activates the interactive drawing."""
        self.map.add_control(self.draw_control)
        self.draw_control.on_draw(self._handle_draw)
        self._show_interface()

    def deactivate(self):
        """Deactivates the interactive drawing."""
        self.draw_control.clear()
        if self.draw_control in self.map.controls:
            self.map.remove(self.draw_control)
        self.drawn_geometries.clear()
        self._hide_interface()

    def _handle_draw(self, _, action, geo_json):
        """Handles the draw event.

        :param str action: The action type.
        :param dict geo_json: The GeoJSON data.
        """
        if action == "created":
            self.drawn_geometries.append(geo_json)
            print(f"Geometry created: {geo_json}")

    def _show_interface(self):
        """Shows the interface for saving the drawn geometries."""
        hbox_layout = self._ipywidgets.Layout(
            display="flex",
            flex_flow="row",
            align_items="stretch",
            width="300px",
            justify_content="space-between",
        )
        self.name_input.value = ""
        self.save_button_control = self._ipyleaflet.WidgetControl(
            widget=self._ipywidgets.HBox(
                [self.name_input, self.save_button], layout=hbox_layout
            ),
            position="topright",
        )

        self.map.add_control(self.save_button_control)

    def _hide_interface(self):
        """Hides the interface for saving the drawn geometries."""
        if self.save_button_control:
            self.map.remove_control(self.save_button_control)
            self.save_button_control = None

    def _save_geometries(self, _b):
        """Saves the drawn geometries.

        :param _b: Not used.
        """
        name = self.name_input.value
        if name and self.drawn_geometries:
            for geometry in self.drawn_geometries:
                geometry["properties"]["name"] = name
            geo_json = {
                "type": "FeatureCollection",
                "features": self.drawn_geometries,
            }
            save_vector(name, geo_json)
            geo_json_layer = self._ipyleaflet.GeoJSON(data=geo_json, name=name)
            self.geo_json_layers[name] = geo_json_layer
            self.vector_layers.append(name)
            self.map.add_layer(geo_json_layer)
            self.deactivate()
            self.toggle_button.value = False


class InteractiveQueryController:
    """A controller for interactive querying on a map.

    Attributes:
        map: The ipyleaflet.Map object.
        _ipyleaflet: The ipyleaflet module.
        _ipywidgets: The ipywidgets module.
        raster_name: The name of the raster layer.
        vector_name: The name of the vector layer.
        width: The width of the map as an int.
        query_control: The query control.

    """

    def __init__(
        self, map_object, ipyleaflet, ipywidgets, rasters, vectors, width, **kwargs
    ):  # pylint: disable=unused-argument
        """Initializes the InteractiveQueryController.

        :param map: The map object.
        :param ipyleaflet: The ipyleaflet module.
        :param ipywidgets: The ipywidgets module.
        """
        self.map = map_object
        self._ipyleaflet = ipyleaflet
        self._ipywidgets = ipywidgets
        self.raster_name = rasters
        self.vector_name = vectors
        self.width = width
        self.query_control = None

    def activate(self):
        """Activates the interactive querying."""
        self.map.on_interaction(self.handle_interaction)
        self.map.default_style = {"cursor": "crosshair"}

    def deactivate(self):
        """Deactivates the interactive querying."""
        self.map.default_style = {"cursor": "default"}
        self.map.on_interaction(self.handle_interaction, remove=True)
        self.clear_popups()

    def handle_interaction(self, **kwargs):
        """Handles the map interaction event.

        :param kwargs: The event arguments.
        """
        if kwargs.get("type") != "click":
            return

        lonlat = kwargs.get("coordinates")
        reprojected_coordinates = reproject_latlon(lonlat)
        raster_output = self.query_raster(reprojected_coordinates)
        vector_output = self.query_vector(reprojected_coordinates)
        self.show_popup(lonlat, raster_output + vector_output)

    def query_raster(self, coordinates):
        """Queries the raster layer.

        :param coordinates: The coordinates.
        :return: The raster output.
        """
        return query_raster(coordinates, self.raster_name)

    def query_vector(self, coordinates):
        """Queries the vector layer.

        :param coordinates: The coordinates.
        :return: The vector output.
        """
        region = get_region(env=os.environ.copy())
        return query_vector(
            coordinates,
            self.vector_name,
            10.0 * ((region["east"] - region["west"]) / self.width),
        )

    def show_popup(self, lonlat, message_content):
        """Shows a popup with the query result.

        :param lonlat: The latitude and longitude coordinates.
        :param message_content: The message content.
        """
        scrollable_container = self._ipywidgets.HTML(
            value=(
                "<div style='max-height: 300px; max-width: 300px; "
                "overflow-y: auto; overflow-x: auto;'>"
                f"{message_content}"
                "</div>"
            )
        )

        popup = self._ipyleaflet.Popup(
            location=lonlat,
            child=scrollable_container,
            close_button=False,
            auto_close=True,
            close_on_escape_key=False,
        )
        self.map.add(popup)

    def clear_popups(self):
        """Clears the popups."""
        for item in reversed(list(self.map.layers)):
            if isinstance(item, self._ipyleaflet.Popup):
                self.map.remove(item)
