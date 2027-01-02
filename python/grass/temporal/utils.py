"""Utility functions and classes for the temporal framework.

(C) 2026 by the GRASS Development Team
This program is free software under the GNU General Public
License (>=v2). Read the file COPYING that comes with GRASS
for details.

:authors: GRASS Development Team
"""

import json
from datetime import datetime


def split_name(name: str, layer=None, mapset=None):
    """Split a map name into its name, layer and mapset.

    Layer and mapset in the name override the supplied defaults.
    """
    if "@" in name:
        name, mapset = name.split("@")[0:2]
    if ":" in name:
        name, layer = name.split(":")[0:2]
    return name, layer, mapset


def build_id(name: str, mapset, layer=None) -> str:
    """Build a map ID in the form name[:layer]@mapset."""
    name, layer, mapset = split_name(name, layer=layer, mapset=mapset)
    if layer is not None:
        return f"{name}:{layer}@{mapset}"
    return f"{name}@{mapset}"


def qualify_id(name: str, mapset: str) -> str:
    """Add a mapset to an unqualified ID, leaving qualified IDs unchanged."""
    return name if "@" in name else name + "@" + mapset


class TemporalJSONEncoder(json.JSONEncoder):
    """Custom JSON encoder with datetime support for GRASS GIS.

    Handles serialization of datetime objects to a ISO 8601-like string,
    that can be handled by SQLite3 and temporal modules.
    Can be used across GRASS modules that need JSON output with temporal data.

    Example:

    .. code-block:: pycon

        >>> import json
        >>> from datetime import datetime
        >>> data = {"timestamp": datetime(2024, 1, 15, 10, 30)}
        >>> json.dumps(data, cls=TemporalJSONEncoder)
        '{"timestamp": "2024-01-15 10:30:00"}'
    """

    def default(self, obj):
        """Override default JSON encoding for datetime objects.

        :param obj: Object to encode
        :return: ISO 8601-like formatted string for datetime objects,
                 or calls parent encoder for other types
        """
        if isinstance(obj, datetime):
            if obj.microsecond > 0:
                return obj.strftime("%Y-%m-%d %H:%M:%S.%f")
            return obj.strftime("%Y-%m-%d %H:%M:%S")
        return super().default(obj)
