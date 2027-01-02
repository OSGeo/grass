"""Test tool name prefixes of grass.tools.Tools class"""

import io

import pytest

from grass.tools import Tools


def test_tool_attribute_access_with_prefix():
    """Check that tool names are listed without the prefix"""
    raster = Tools(prefix="r")
    assert "slope_aspect" in dir(raster)
    assert "mask" in dir(raster)
    assert "r_slope_aspect" not in dir(raster)


def test_tool_attribute_access_with_long_prefix():
    """Check that tool names are listed without a prefix which contains a dot"""
    simwe = Tools(prefix="r.sim")
    assert "water" in dir(simwe)
    assert "sediment" in dir(simwe)
    assert "slope_aspect" not in dir(simwe)


def test_tools_of_other_prefix_are_not_listed():
    """Check that only tools with the prefix are listed"""
    raster = Tools(prefix="r")
    assert "gisenv" not in dir(raster)
    assert "g_gisenv" not in dir(raster)
    # The r3 tools start with the same letter, but their prefix is different.
    assert "3_info" not in dir(raster)


def test_standard_attributes_are_listed_with_prefix():
    """Check that methods of the class are listed next to the tool names"""
    raster = Tools(prefix="r")
    assert "run" in dir(raster)
    assert "call_cmd" in dir(raster)


def test_tool_doc_access_with_prefix():
    """Check that tools accessed without the prefix have doc strings"""
    raster = Tools(prefix="r")
    assert raster.slope_aspect.__doc__
    assert raster.mask.__doc__


def test_tool_doc_shows_full_tool_name():
    """Check that the doc string has the tool name including the prefix"""
    raster = Tools(prefix="r")
    assert "r.slope.aspect" in raster.slope_aspect.__doc__


def test_tool_which_is_keyword_with_prefix_applied():
    """Check that when prefix is applied we support trailing underscore"""
    vector = Tools(prefix="v")
    raster = Tools(prefix="r")
    assert "v.import" in vector.import_.__doc__
    assert "r.import" in raster.import_.__doc__


def test_tool_which_is_keyword_is_listed_without_underscore():
    """Check that the listed name is the plain tool name without the prefix"""
    vector = Tools(prefix="v")
    assert "import" in dir(vector)
    assert "import_" not in dir(vector)
    assert "v.import" in getattr(vector, "import").__doc__


def test_tool_by_prefix_shows_full_tool_name_in_error():
    """Check that the error has both the name used and the full tool name"""
    raster = Tools(prefix="r")
    with pytest.raises(
        AttributeError, match=r"sloppy_respect \(r\.sloppy\.respect\) not found"
    ):
        raster.sloppy_respect(map="surface")


def test_misspelling_with_prefix_suggests_name_without_prefix():
    """Check that the suggestion is a name which works with the object"""
    raster = Tools(prefix="r")
    with pytest.raises(AttributeError, match=r"but found slope_aspect\)"):
        raster.sloppy_respect()


def test_full_tool_name_is_not_accepted_with_prefix():
    """Check that the prefix is always added, so a full name is not found"""
    raster = Tools(prefix="r")
    with pytest.raises(AttributeError, match=r"r_info \(r\.r\.info\) not found"):
        raster.r_info(map="surface")


def test_tool_of_other_prefix_is_not_accepted():
    """Check that a tool which does not have the prefix is not found"""
    raster = Tools(prefix="r")
    with pytest.raises(AttributeError, match=r"g_region \(r\.g\.region\) not found"):
        raster.g_region(flags="p")


def test_wrong_attribute_with_prefix():
    """Check a wrong attribute results in an exception with its name"""
    raster = Tools(prefix="r")
    with pytest.raises(AttributeError, match="execute_big_command"):
        raster.execute_big_command()


def test_tool_prefix_raster(xy_dataset_session):
    """Check that raster tools run when called without the prefix"""
    raster = Tools(session=xy_dataset_session, prefix="r")
    raster.mapcalc(expression="streams = if(row() > 1, 1, null())")
    raster.buffer(input="streams", output="buffer", distance=1)
    assert raster.info(map="streams", format="json")["datatype"] == "CELL"


def test_tool_prefix_vector(xy_dataset_session):
    """Check that vector tools run when called without the prefix"""
    vector = Tools(session=xy_dataset_session, prefix="v")
    vector.edit(map="points", type="point", tool="create")
    # The ASCII format is for one point with no categories.
    vector.edit(
        map="points",
        type="point",
        tool="add",
        input=io.StringIO("P 1 0\n  10 20"),
        flags="n",
    )
    vector.buffer(input="points", output="buffer", distance=1)
    assert vector.info(map="buffer", format="json")["areas"] == 1


def test_tool_long_prefix_runs(xy_dataset_session):
    """Check that a tool runs when called without a prefix which contains a dot"""
    random = Tools(session=xy_dataset_session, prefix="r.random")
    raster = Tools(session=xy_dataset_session, prefix="r")
    random.surface(output="surface", seed=42)
    assert raster.info(map="surface", format="json")["datatype"] == "CELL"


def test_run_takes_full_tool_name_with_prefix(xy_dataset_session):
    """Check that the prefix is not applied to functions which take a tool name"""
    raster = Tools(session=xy_dataset_session, prefix="r")
    assert raster.run("g.region", flags="p", format="json")["cells"] == 1
    assert raster.run_cmd(["g.region", "-p", "format=json"])["cells"] == 1
