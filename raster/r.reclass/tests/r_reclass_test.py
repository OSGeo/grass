import io


def test_reclass_of_reclass_with_no_category_mapped(session_tools):
    """Reclass of a reclass which maps no category is all null"""
    session_tools.r_mapcalc(expression="base = 2000000000")
    session_tools.r_reclass(
        input="base", output="rc1", rules=io.StringIO("2000000000 = 5")
    )
    session_tools.r_reclass(input="rc1", output="rc2", rules=io.StringIO("1 = 7"))
    assert session_tools.r_univar(map="rc2", format="json")["n"] == 0
