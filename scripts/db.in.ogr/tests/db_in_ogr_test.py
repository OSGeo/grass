"""Tests of column types of CSV files imported by db.in.ogr"""

import pytest

import grass.script as gs
from grass.tools import Tools

CSV_CONTENT = """\
id,name,height,measured,zip
1,one,1.5,2024-01-02,01234
2,two,2,2024-01-03,00501
"""

TEXT_TYPES = {
    "id": "TEXT",
    "name": "TEXT",
    "height": "TEXT",
    "measured": "TEXT",
    "zip": "TEXT",
}

# Values with leading zeros are identifiers, so GDAL keeps them as text.
DETECTED_TYPES = {
    "id": "INTEGER",
    "name": "TEXT",
    "height": "DOUBLE PRECISION",
    "measured": "DATE",
    "zip": "TEXT",
}


@pytest.fixture
def csv_file(tmp_path):
    """CSV file with columns of different types"""
    path = tmp_path / "data.csv"
    path.write_text(CSV_CONTENT)
    return path


def column_types(table, env):
    """Get dictionary of column names and types, without the category column"""
    columns = gs.db_describe(table, env=env)["cols"]
    return {name: sql_type for name, sql_type, _ in columns if name != "cat"}


def test_csv_columns_are_text_by_default(xy_empty_dataset_session, csv_file):
    """All columns are text without the flag"""
    tools = Tools(session=xy_empty_dataset_session)
    tools.db_in_ogr(input=csv_file, output="data")
    assert column_types("data", xy_empty_dataset_session.env) == TEXT_TYPES


@pytest.mark.parametrize("gdal_doo", [None, "AUTODETECT_SIZE_LIMIT=2000000"])
def test_types_detected_with_flag(xy_empty_dataset_session, csv_file, gdal_doo):
    """Types are detected with the flag, also with other open options present"""
    tools = Tools(session=xy_empty_dataset_session)
    tools.db_in_ogr(input=csv_file, output="data", gdal_doo=gdal_doo, flags="a")
    assert column_types("data", xy_empty_dataset_session.env) == DETECTED_TYPES


def test_explicit_open_option_overrides_flag(xy_empty_dataset_session, csv_file):
    """Value of the open option provided by the user is used over the flag"""
    tools = Tools(session=xy_empty_dataset_session)
    tools.db_in_ogr(
        input=csv_file, output="data", gdal_doo="AUTODETECT_TYPE=NO", flags="a"
    )
    assert column_types("data", xy_empty_dataset_session.env) == TEXT_TYPES


def test_csvt_file_overrides_flag(xy_empty_dataset_session, csv_file):
    """Types from a .csvt file are used over the detected ones"""
    csv_file.with_suffix(".csvt").write_text(
        '"String","String","Real","String","Integer"\n'
    )
    tools = Tools(session=xy_empty_dataset_session)
    tools.db_in_ogr(input=csv_file, output="data", flags="a")
    assert column_types("data", xy_empty_dataset_session.env) == {
        "id": "TEXT",
        "name": "TEXT",
        "height": "DOUBLE PRECISION",
        "measured": "TEXT",
        "zip": "INTEGER",
    }
