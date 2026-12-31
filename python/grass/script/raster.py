"""
Raster related functions to be used in Python scripts.

:Usage:
  .. code-block:: python

    from grass.script import raster as grass

    grass.raster_history(map)


SPDX-FileCopyrightText: 2008-2011 GRASS Development Team
SPDX-License-Identifier: GPL-2.0-or-later

.. sectionauthor:: Glynn Clements
.. sectionauthor:: Martin Landa <landa.martin gmail.com>
"""

from __future__ import annotations

import os
import string
from pathlib import Path

from .core import (
    gisenv,
    find_file,
    tempfile,
    run_command,
    read_command,
    region_env,
    write_command,
    feed_command,
    warning,
    fatal,
)
from grass.exceptions import CalledModuleError
from .utils import (
    _query_coordinates,
    float_or_dms,
    parse_key_val,
    try_remove,
    append_node_pid,
    append_uuid,
)


def raster_history(map, overwrite=False, env=None):
    """Set the command history for a raster map to the command used to
    invoke the script (interface to `r.support`).

    :param str map: map name
    :param env: environment

    :return: True on success
    :return: False on failure

    """
    current_mapset = gisenv(env)["MAPSET"]
    if find_file(name=map, env=env)["mapset"] != current_mapset:
        warning(
            _(
                "Unable to write history for <%(map)s>. "
                "Raster map <%(map)s> not found in current mapset."
            )
            % {"map": map},
            env=env,
        )
        return False

    if overwrite is True:
        historyfile = tempfile(env=env)
        Path(historyfile).write_text(os.environ["CMDLINE"])
        run_command("r.support", map=map, loadhistory=historyfile, env=env)
        try_remove(historyfile)
    else:
        run_command("r.support", map=map, history=os.environ["CMDLINE"], env=env)
    return True


def raster_info(map, env=None):
    """Return information about a raster map (interface to
    `r.info -gre`).

    :Example:
      .. code-block:: pycon

        >>> raster_info("elevation")  # doctest: +ELLIPSIS, +NORMALIZE_WHITESPACE
        {'north': 228500.0, 'south': 215000.0, ... 'cols': '1500', ... 'creator':
         '"helena"', ...}

    :param str map: map name
    :param env: environment
    :return: parsed raster info
    """

    def float_or_null(s):
        if s == "NULL":
            return None
        return float(s)

    s = read_command("r.info", flags="gre", map=map, env=env)
    kv = parse_key_val(s)
    for k in ["min", "max"]:
        kv[k] = float_or_null(kv[k])
    for k in ["north", "south", "east", "west"]:
        kv[k] = float(kv[k])
    for k in ["nsres", "ewres"]:
        kv[k] = float_or_dms(kv[k])
    return kv


def mapcalc(
    exp,
    quiet=False,
    superquiet=False,
    verbose=False,
    overwrite=False,
    seed=None,
    nprocs=None,
    env=None,
    **kwargs,
):
    """Interface to r.mapcalc.

    The *nprocs* parameter currently defaults to 1
    which may change in the future to using all cores.
    Pass a value explicitly if you have specific requirements on the number of cores.
    Explicit ``nprocs=0`` uses all cores.

    :param str exp: expression
    :param bool quiet: True to run quietly (``--q``)
    :param bool superquiet: True to run extra quietly (``--qq``)
    :param bool verbose: True to run verbosely (``--v``)
    :param bool overwrite: True to enable overwriting the output (``--o``)
    :param seed: an integer used to seed the random-number generator for the
                 rand() function. If not provided, r.mapcalc uses automatic seeding.
    :param nprocs: Number of threads for parallel computing
    :param dict env: dictionary of environment variables for child process
    :param kwargs:
    """
    # Handle backwards compatibility: convert seed="auto" to None
    if seed == "auto":
        seed = None

    t = string.Template(exp)
    e = t.substitute(**kwargs)

    # Default to 1 to keep the same behavior in the API even with parallelized r.mapcalc,
    # but for explicit 0, do pass through.
    if nprocs is None:
        nprocs = 1

    try:
        write_command(
            "r.mapcalc",
            file="-",
            stdin=e,
            env=env,
            seed=seed,
            nprocs=nprocs,
            quiet=quiet,
            superquiet=superquiet,
            verbose=verbose,
            overwrite=overwrite,
        )
    except CalledModuleError:
        fatal(
            _("An error occurred while running r.mapcalc with expression: %s") % e,
            env=env,
        )


def mapcalc_start(
    exp,
    quiet=False,
    superquiet=False,
    verbose=False,
    overwrite=False,
    seed=None,
    nprocs=None,
    env=None,
    **kwargs,
):
    """Interface to r.mapcalc, doesn't wait for it to finish, returns Popen object.

    >>> output = "newele"
    >>> input = "elevation"
    >>> expr1 = '"%s" = "%s" * 10' % (output, input)
    >>> expr2 = "..."  # etc.
    >>> # launch the jobs:
    >>> p1 = mapcalc_start(expr1)
    >>> p2 = mapcalc_start(expr2)
    >>> # wait for them to finish:
    >>> p1.wait()
    0
    >>> p2.wait()
    1
    >>> run_command("g.remove", flags="f", type="raster", name=output)

    The *nprocs* parameter currently defaults to 1
    which may change in the future to using all cores.
    Pass a value explicitly if you have specific requirements on the number of cores.
    Explicit ``nprocs=0`` uses all cores.

    :param str exp: expression
    :param bool quiet: True to run quietly (``--q``)
    :param bool superquiet: True to run extra quietly (``--qq``)
    :param bool verbose: True to run verbosely (``--v``)
    :param bool overwrite: True to enable overwriting the output (``--o``)
    :param seed: an integer used to seed the random-number generator for the
                 rand() function. If not provided, r.mapcalc uses automatic seeding.
    :param nprocs: Number of threads for parallel computing
    :param dict env: dictionary of environment variables for child process
    :param kwargs:

    :return: Popen object
    """
    # Handle backwards compatibility: convert seed="auto" to None
    if seed == "auto":
        seed = None

    t = string.Template(exp)
    e = t.substitute(**kwargs)

    # Default to 1 to keep the same behavior in the API even with parallelized r.mapcalc,
    # but for explicit 0, do pass through.
    if nprocs is None:
        nprocs = 1

    p = feed_command(
        "r.mapcalc",
        file="-",
        env=env,
        seed=seed,
        nprocs=nprocs,
        quiet=quiet,
        superquiet=superquiet,
        verbose=verbose,
        overwrite=overwrite,
    )
    p.stdin.write(e)
    p.stdin.close()
    return p


def raster_what(map, coord, env=None, localized=False):
    """Interface to r.what

    >>> raster_what("elevation", [[640000, 228000]])
    [{'elevation': {'value': '102.479', 'label': '', 'color': '255:214:000'}}]

    :param str map: the map name
    :param list coord: a list of list containing all the point that you want to query
    :param env:
    """
    map_list = [map] if isinstance(map, (bytes, str)) else map

    sep = "|"
    # separator '|' not included in command
    # because | is causing problems on Windows
    # change separator?
    ret = read_command(
        "r.what",
        flags="rf",
        map=",".join(map_list),
        coordinates=_query_coordinates(coord),
        null=_("No data"),
        quiet=True,
        env=env,
    )
    data = []
    if not ret:
        return data

    if localized:
        labels = (_("value"), _("label"), _("color"))
    else:
        labels = ("value", "label", "color")
    for item in ret.splitlines():
        line = item.split(sep)[3:]
        for i, map_name in enumerate(map_list):
            tmp_dict = {map_name: {}}
            for j in range(len(labels)):
                tmp_dict[map_name][labels[j]] = line[i * len(labels) + j]

            data.append(tmp_dict)

    return data


class MaskManager:
    """Context manager for setting and managing 2D raster mask.

    The context manager makes it possible to have custom mask for the current process.
    In the following example, we set the mask using *r.mask* which creates a new
    raster which represents the mask. The mask is deactivated at the end of the
    context by the context manager and the raster is removed.

    >>> import grass.script as gs
    >>> gs.run_command("g.region", raster="elevation")
    >>> with gs.MaskManager():
    ...     gs.run_command("r.mask", raster="lakes")
    ...     gs.parse_command("r.univar", map="elevation", format="json")["n"]
    36011

    The *mask_name* can be a name of an existing raster map and in that case,
    that raster map is used directly as is. If the raster map does not exist,
    the name will be used for the mask once it is created (with *r.mask*).

    The following example uses an existing raster map directly as the mask.
    The mask is disabled at the end of the context, but the raster map is not
    removed.

    >>> with gs.MaskManager(mask_name="lakes@PERMANENT"):
    ...     gs.parse_command("r.univar", map="elevation", format="json")["n"]
    36011

    Example using explicit activate and deactivate:

    >>> manager = gs.MaskManager()
    >>> manager.activate()  # doctest: +ELLIPSIS
    <...MaskManager object at ...>
    >>> try:
    ...     # Create mask with r.mask
    ...     gs.run_command("r.mask", raster="lakes")
    ...     gs.parse_command("r.univar", map="elevation", format="json")["n"]
    ... finally:
    ...     manager.deactivate()
    36011


    Note the difference between using the name of an existing raster map directly
    and using *r.mask* to create a new mask. Both zeros and NULL values are used
    to represent mask resulting in NULL cells, while *r.mask*
    by default sets the mask in the way that only NULL values in the original raster
    result in NULL cells.

    If *mask_name* is not provided, it generates a unique name using node (computer)
    name, PID (current process ID), and unique ID (UUID).
    In this case, the raster map representing the mask is removed if it exists at the
    end of the context.
    Optionally, the context manager can remove the raster map at the end of the context
    when *remove* is set to `True`.
    The defaults for the removal of a mask raster are set to align with the two main use
    cases which is creating the mask within the context and using an existing raster as
    a mask.

    Name of the raster mask is available as the *mask_name* attribute and can be used to
    directly create a mask (without the need to use *r.mask*). The following example
    uses the attribute to create a mask directly by name. This is equivalent to the
    basic case where a raster named `MASK` is created directly by the user in an
    interactive session.

    >>> with gs.MaskManager() as manager:
    ...     gs.run_command(
    ...         "r.mapcalc", expression=f"{manager.mask_name} = row() < col()"
    ...     )
    ...     gs.run_command("r.mapcalc", expression="masked_elevation = elevation")

    In the background, this class manages the `GRASS_MASK` environment variable.
    It modifies the current system environment or the one provided. It does not
    create a copy internally. However, the modified environment is available as
    the *env* attribute for convenience and consistency with other managers
    which provide this attribute.

    The following code creates a copy of the global environment and lets the manager
    modify it. The copy is then available as the *env* attribute.

    >>> with gs.MaskManager(env=os.environ.copy()) as manager:
    ...     gs.run_command(
    ...         "r.mapcalc",
    ...         expression=f"{manager.mask_name} = row() < col()",
    ...         env=manager.env,
    ...     )
    ...     gs.run_command(
    ...         "r.mapcalc",
    ...         expression="masked_elevation_env = elevation",
    ...         env=manager.env,
    ...     )
    """

    def __init__(
        self,
        mask_name: str | None = None,
        env: dict[str, str] | None = None,
        remove: bool | None = None,
    ):
        """
        Initializes the MaskManager.

        :param mask_name: Name of the raster mask. Generated if not provided.
        :param env: Environment to use. Defaults to modifying os.environ.
        :param remove: If True, the raster mask will be removed when the context exits.
                       Defaults to True if the mask name is generated,
                       and False if a mask name is provided.
        """
        self.env = env if env is not None else os.environ
        self._original_value = None

        if mask_name is None:
            self.mask_name = append_uuid(append_node_pid("mask"))
            self._remove = True if remove is None else remove
        else:
            self.mask_name = mask_name
            self._remove = False if remove is None else remove
        self._active = False

    def activate(self):
        """Set mask in the given environment.

        Sets the `GRASS_MASK` environment variable to the provided or
        generated mask name.

        :return: Returns the MaskManager instance.
        """
        if self._active:
            return None
        self._original_value = self.env.get("GRASS_MASK")
        self.env["GRASS_MASK"] = self.mask_name
        self._active = True
        return self

    def deactivate(self):
        """Restore the previous mask state.

        Restores the original value of `GRASS_MASK` and optionally removes
        the raster mask.

        :param exc_type: Exception type, if any.
        :param exc_val: Exception value, if any.
        :param exc_tb: Traceback, if any.
        """
        if not self._active:
            return
        if self._original_value is not None:
            self.env["GRASS_MASK"] = self._original_value
        else:
            self.env.pop("GRASS_MASK", None)

        if self._remove:
            run_command(
                "g.remove",
                type="raster",
                name=self.mask_name,
                flags="f",
                env=self.env,
                quiet=True,
            )
        self._active = False

    def __enter__(self):
        return self.activate()

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.deactivate()


class RegionManager:
    """Context manager for temporarily setting the computational region.

    This context manager makes it possible to safely modify the computational region
    (for example via *g.region*) within a *with* block. When the context exits, the original region
    settings are automatically restored. This is useful in scripts or functions that need to
    work with a specific region without permanently altering the user's working environment.

    The new region can be defined either by passing *g.region* parameters as keyword
    arguments when initializing the context or by calling *g.region* directly within
    the context.

    The original region is saved at the beginning of the context and restored at the end.

    Example with explicit region parameters:

    >>> import grass.script as gs
    >>> gs.run_command("g.region", raster="elevation")
    >>> with gs.RegionManager(n=226000, s=222000, w=634000, e=638000):
    ...     gs.parse_command("r.univar", map="elevation", format="json")["cells"]
    160000

    Example matching a raster map's region:

    >>> with gs.RegionManager(raster="elevation"):
    ...     gs.run_command("r.slope.aspect", elevation="elevation", slope="slope")

    Example using g.region:

    >>> with gs.RegionManager():
    ...     gs.run_command("g.region", n=226000, s=222000, w=634000, e=638000)
    ...     gs.parse_command("r.univar", map="elevation", format="json")["cells"]
    160000

    Example using a saved region:

    >>> gs.run_command("g.region", save="study_area", s=1000, n=1100, w=1000, e=1100)
    >>> with gs.RegionManager(region="study_area"):
    ...     gs.parse_command("r.univar", map="elevation", format="json")["cells"]
    100

    Example using :py:meth:`~grass.script.raster.RegionManager.set_region`:

    >>> with gs.RegionManager() as manager:
    ...     manager.set_region(n=226000, s=222000, w=634000, e=638000)
    ...     gs.parse_command("r.univar", map="elevation", format="json")["cells"]
    160000

    Example using :py:meth:`~grass.script.raster.RegionManager.save` to store the temporarily
    modified region under a persistent name so it can be reused after the context exits:

    >>> with gs.RegionManager(raster="elevation") as manager:
    ...     manager.save("elevation_region")

    Example using explicit activate and deactivate:

    >>> manager = gs.RegionManager(raster="elevation")
    >>> manager.activate()  # doctest: +ELLIPSIS
    <...RegionManager object at ...>
    >>> try:
    ...     gs.run_command(
    ...         "r.slope.aspect", elevation="elevation", slope="slope_activated"
    ...     )
    ... finally:
    ...     manager.deactivate()

    If no environment is provided, the global environment is used. When running parallel
    processes in the same mapset that modify region settings, it is useful to use a copy
    of the global environment. The following code creates the copy of the global environment
    and lets the manager modify it. The copy is then available as the *env* attribute.

    >>> with gs.RegionManager(raster="elevation", env=os.environ.copy()) as manager:
    ...     gs.run_command("r.univar", map="elevation", env=manager.env)

    In the background, this class manages the `WIND_OVERRIDE` environment variable
    that holds the unique name of the saved region to use.
    """

    def __init__(self, env: dict[str, str] | None = None, **kwargs):
        """
        Initializes the RegionManager.

        :param env: Environment to use.
                    Defaults to modifying :external:py:data:`os.environ`.
        :param kwargs: Keyword arguments passed to `g.region`
        """
        self.env = env if env is not None else os.environ
        self._original_value = None
        self.region_name = append_uuid(append_node_pid("region"))
        self._region_inputs = kwargs or {}
        self._active = False

    def set_region(self, **kwargs):
        """Sets region.

        :param kwargs: Keyword arguments with g.region parameters
        """
        run_command("g.region", **kwargs, env=self.env)

    def save(self, name, overwrite=None):
        """Save the temporarily modified region under a persistent name.

        :param name: Name of the region to save.
        :param overwrite: Whether to overwrite an existing saved region.
        """
        run_command("g.region", save=name, overwrite=overwrite, env=self.env)

    def activate(self):
        """Sets the `WIND_OVERRIDE` environment variable to the generated region name.

        :return: Returns the :class:`RegionManager` instance.
        """
        if self._active:
            return None
        self._original_value = self.env.get("WIND_OVERRIDE")
        run_command(
            "g.region", save=self.region_name, env=self.env, **self._region_inputs
        )
        self.env["WIND_OVERRIDE"] = self.region_name
        self._active = True
        return self

    def deactivate(self):
        """Restore the previous region state.

        Restores the original value of `WIND_OVERRIDE`.

        :param exc_type: Exception type, if any.
        :param exc_val: Exception value, if any.
        :param exc_tb: Traceback, if any.
        """
        if not self._active:
            return
        if self._original_value is not None:
            self.env["WIND_OVERRIDE"] = self._original_value
        else:
            self.env.pop("WIND_OVERRIDE", None)

        run_command(
            "g.remove",
            flags="f",
            quiet=True,
            type="region",
            name=self.region_name,
            env=self.env,
        )
        self._active = False

    def __enter__(self):
        return self.activate()

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.deactivate()


class RegionManagerEnv:
    """Context manager for temporarily setting the computational region.

    See :class:`RegionManager`. Unlike :class:`RegionManager`, this class uses
    `GRASS_REGION` instead of `WIND_OVERRIDE`. The advantage is that, during normal
    context usage, no region files are written to disk.
    The disadvantage is that simply calling *g.region* within the context will not affect
    the temporary region, but the global one, which can be confusing.

    The :py:meth:`.save` method intentionally writes the temporarily modified region to
    a saved region file.

    Example with explicit region parameters:

    >>> import grass.script as gs
    >>> gs.run_command("g.region", raster="elevation")
    >>> with gs.RegionManagerEnv(n=226000, s=222000, w=634000, e=638000):
    ...     gs.parse_command("r.univar", map="elevation", format="json")["cells"]
    160000

    Example using a saved region:

    >>> gs.run_command(
    ...     "g.region", save="study_area_env", s=1000, n=1100, w=1000, e=1100
    ... )
    >>> with gs.RegionManagerEnv(region="study_area_env"):
    ...     gs.parse_command("r.univar", map="elevation", format="json")["cells"]
    100

    Example with :py:meth:`.set_region`:

    >>> with gs.RegionManagerEnv() as manager:
    ...     manager.set_region(n=226000, s=222000, w=634000, e=638000)
    ...     gs.parse_command("r.univar", map="elevation", format="json")["cells"]
    160000

    This is identical to:

    >>> with gs.RegionManagerEnv() as manager:
    ...     manager.env["GRASS_REGION"] = gs.region_env(
    ...         n=226000, s=222000, w=634000, e=638000
    ...     )
    ...     gs.parse_command("r.univar", map="elevation", format="json")["cells"]
    160000

    Example using :py:meth:`.save`: to store the temporarily modified region under
    a persistent name so it can be reused after the context exits:

    >>> with gs.RegionManagerEnv(raster="elevation") as manager:
    ...     manager.save("elevation_region", overwrite=True)

    Example using explicit activate and deactivate:

    >>> manager = gs.RegionManagerEnv(raster="elevation")
    >>> manager.activate()  # doctest: +ELLIPSIS
    <...RegionManagerEnv object at ...>
    >>> try:
    ...     manager.set_region(n=226000, s=222000, w=634000, e=638000)
    ...     gs.parse_command("r.univar", map="elevation", format="json")["cells"]
    ... finally:
    ...     manager.deactivate()
    160000

    .. caution::

        To set region within the context, do not call *g.region*,
        use :py:meth:`.set_region` instead.
    """

    def __init__(self, env: dict[str, str] | None = None, **kwargs):
        """
        Initializes the RegionManagerEnv.

        :param env: Environment to use.
                    Defaults to modifying :external:py:data:`os.environ`.
        :param kwargs: Keyword arguments passed to `g.region`
        """
        self.env = env if env is not None else os.environ
        self._original_value = None
        self._region_inputs = kwargs or {}
        self._active = False

    def set_region(self, **kwargs):
        """Sets region.

        :param kwargs: Keyword arguments with g.region parameters
        """
        self.env["GRASS_REGION"] = region_env(**kwargs, env=self.env)

    def save(self, name, overwrite=None):
        """Save the temporarily modified region under a persistent name.

        :param name: Name of the region to save.
        :param overwrite: Whether to overwrite an existing saved region.
        """
        run_command("g.region", save=name, overwrite=overwrite, env=self.env)

    def activate(self):
        """Sets the `GRASS_REGION` environment variable to the generated region name.

        :return: Returns the :class:`RegionManagerEnv` instance.
        """
        if self._active:
            return None
        self._original_value = self.env.get("GRASS_REGION")
        self.env["GRASS_REGION"] = region_env(**self._region_inputs, env=self.env)
        self._active = True
        return self

    def deactivate(self):
        """Restore the previous region state.

        Restores the original value of `GRASS_REGION`.

        :param exc_type: Exception type, if any.
        :param exc_val: Exception value, if any.
        :param exc_tb: Traceback, if any.
        """
        if not self._active:
            return
        if self._original_value is not None:
            self.env["GRASS_REGION"] = self._original_value
        else:
            self.env.pop("GRASS_REGION", None)
        self._active = False

    def __enter__(self):
        return self.activate()

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.deactivate()
