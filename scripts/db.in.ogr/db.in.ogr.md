## DESCRIPTION

*db.in.ogr* imports attribute tables in various formats as supported by
the [OGR library](https://gdal.org/) on the local system (DBF, CSV,
PostgreSQL, SQLite, MySQL, ODBC, etc.). Optionally a unique **key** (ID)
column can be added to the table.

## EXAMPLES

### Import CSV file

By default, all columns of a CSV file are imported as text. Use the **-a**
flag to let GDAL detect the column types from the data:

```sh
db.in.ogr -a input=koeppen_gridcode.csv output=koeppen_gridcode
db.describe -c koeppen_gridcode
db.select table=koeppen_gridcode
```

The flag is equivalent to `gdal_doo="AUTODETECT_TYPE=YES"`. GDAL inspects only
the beginning of the file (1 MB by default), and later values which do not match
the detected type are imported as NULL. For larger files, the inspected size (in
bytes) can be increased using the `AUTODETECT_SIZE_LIMIT` open option in
**gdal_doo**.

Alternatively, the column types (Integer, Real, String, Date, Time, and
DateTime) can be specified in a descriptive file with the same name as the CSV
file, but with the .csvt extension
([see details about the .csvt extension](https://gdal.org/en/stable/drivers/vector/csv.html)).
When this file exists, it is always used and the **-a** flag has no effect.

### Import DBF table

Import of a DBF table with additional unique key column (e.g., needed
for *[v.in.db](v.in.db.md)*).

```sh
db.in.ogr input=/path/to/mydata.dbf output=census_raleigh key=myid
db.describe -c census_raleigh
```

### Import of a SQLite table

```sh
db.in.ogr input=/path/to/sqlite.db db_table=census_raleigh output=census_raleigh
```

### Import of a PostgreSQL table

```sh
# HINT: if the database contains spatial tables, but you want to import a non-spatial
table, set the environmental variable PG_LIST_ALL_TABLES to YES before importing

db.in.ogr input="PG:host=localhost dbname=ecad user=neteler" \
          db_table=ecad_verona_tmean output=ecad_verona_tmean
db.select table=ecad_verona_tmean
db.describe -c ecad_verona_tmean
```

### Import XLS file

To force reading headers, define environmental variable
`OGR_XLS_HEADERS='FORCE'`. Parameter **db_table** refers to the list
within XLS file.

```sh
export OGR_XLS_HEADERS='FORCE'
db.in.ogr input=address.xls db_table=address_data
```

## SEE ALSO

*[db.select](db.select.md), [v.in.ogr](v.in.ogr.md),
[v.in.db](v.in.db.md)*

[GRASS SQL interface](sql.md)

## AUTHOR

Markus Neteler
