#!/usr/bin/env python3

############################################################################
#
# MODULE:       db.out.ogr
# AUTHOR(S):   	Markus Neteler
#               Converted to Python by Glynn Clements
# PURPOSE:      exports attribute tables into various formats
# SPDX-FileCopyrightText: 2007-2014 Markus Neteler
# SPDX-FileCopyrightText: GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later
#
#############################################################################

# %module
# % description: Exports attribute tables into various formats.
# % keyword: database
# % keyword: export
# % keyword: output
# % keyword: attribute table
# %end

# %option G_OPT_V_INPUT
# % key: input
# % label: GRASS table name
# % required: yes
# %end

# %option G_OPT_F_OUTPUT
# % key: output
# % description: Output table file name or DB connection string
# % required : yes
# %end

# %option G_OPT_V_FIELD
# % required: no
# %end

# %option
# % key: format
# % type: string
# % description: Table format
# % required: yes
# % options: CSV,DBF,GML,MySQL,PostgreSQL,SQLite
# % answer: CSV
# %end

# %option
# % key: table
# % type: string
# % key_desc: name
# % description: Name for output table (default: input name)
# % required: no
# %end

from pathlib import Path

from grass.script.utils import try_remove, basename
from grass.script import core as gcore
from grass.exceptions import CalledModuleError


def main():
    input = options["input"]
    layer = options["layer"]
    format = options["format"]
    output = options["output"]

    if format.lower() == "dbf":
        format = "ESRI_Shapefile"

    output_layer = options["table"] or None
    if not output_layer and format.lower() == "csv":
        output_layer = basename(output, "csv")

    # is there a simpler way of testing for --overwrite?
    dbffile = input + ".dbf"
    if Path(dbffile).exists() and not gcore.overwrite():
        gcore.fatal(_("File <%s> already exists") % dbffile)

    try:
        gcore.run_command(
            "v.out.ogr",
            quiet=True,
            input=input,
            layer=layer,
            output=output,
            format=format,
            type="point,line,area",
            output_layer=output_layer,
        )
    except CalledModuleError:
        gcore.fatal(_("Module <%s> failed") % "v.out.ogr")

    if format == "ESRI_Shapefile":
        if output.endswith(".dbf"):
            outname = Path(output)
        else:
            outname = Path(output) / (Path(output_layer or input).name + ".dbf")
        for ext in (".shp", ".shx", ".prj"):
            try_remove(outname.with_suffix(ext))
    elif format.lower() == "csv":
        outname = Path(output)
        if outname.is_dir():
            outname /= Path(output_layer).name + ".csv"
    else:
        outname = output_layer or input

    gcore.message(_("Exported table <%s>") % outname)


if __name__ == "__main__":
    options, flags = gcore.parser()
    main()
