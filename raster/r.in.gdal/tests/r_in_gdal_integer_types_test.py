# SPDX-FileCopyrightText: 2026 Vaclav Petras
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests of importing short integer types into uncompressed maps"""

import pytest

from grass.tools import Tools

# rows_raster from the shared fixture has 5 rows of 6 columns. The values
# span each type, Int16 with negative values.
VALUES = {
    "Byte": "row() * 50",
    "UInt16": "row() * 13000",
    "Int16": "row() * 10 - 40",
}


@pytest.mark.parametrize("gdal_type", list(VALUES))
def test_short_integer_type_uncompressed(session_in_mapset, tmp_path, gdal_type):
    """Values of short integer types are imported unchanged into an uncompressed map

    Uncompressed integer maps store each value with the number of bytes
    which r.in.gdal sets for the type, unlike compressed maps.
    """
    tools = Tools(session=session_in_mapset)
    tools.r_mapcalc(expression=f"source = {VALUES[gdal_type]}")
    tif = tmp_path / f"{gdal_type}.tif"
    tools.r_out_gdal(input="source", output=tif, format="GTiff", type=gdal_type)
    env = session_in_mapset.env.copy()
    env["GRASS_COMPRESSOR"] = "NONE"
    Tools(env=env).r_in_gdal(input=tif, output="imported", flags="o")

    assert tools.r_compress(map="imported", flags="g").text.split("|")[2] == "NONE"
    tools.r_mapcalc(expression="differs = imported != source")
    stats = tools.r_univar(map="differs", format="json")
    assert stats["n"] == 30
    assert stats["sum"] == 0
