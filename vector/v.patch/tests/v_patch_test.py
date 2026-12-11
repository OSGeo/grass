"""Tests of v.patch"""

from io import StringIO

from grass.tools import Tools


def test_table_flag_continues_categories(xy_dataset_session):
    """With -e, categories of the next map continue right after the last one"""
    tools = Tools(session=xy_dataset_session)
    for name in ("first", "second"):
        tools.v_in_ascii(input=StringIO("0|0|10\n1|0|11\n2|0|12\n"), output=name)
    tools.v_patch(input=["first", "second"], output="patched", flags="e")

    categories = tools.v_category(input="patched", option="print").text.split()
    assert categories == ["1", "2", "3", "4", "5", "6"]
    records = tools.v_db_select(map="patched", format="json")["records"]
    assert sorted(record["cat"] for record in records) == [1, 2, 3, 4, 5, 6]
