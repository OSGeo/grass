"""Tests of v.colors.out"""

import pytest

import grass.script as gs
from grass.tools import Tools, ToolError

# Same as GNAME_MAX in include/grass/gis.h
GNAME_MAX = 256


def validate_plain_text_output(data):
    """Validate the structure and content of the plain text output."""
    assert data
    assert len(data) == 8, "The output does not match the expected number of items (8)."
    expected = {
        "1 0:191:191",
        "20.8 0:255:0",
        "40.6 255:255:0",
        "60.4 255:127:0",
        "80.2 191:127:63",
        "100 200:200:200",
        "nv 255:255:255",
        "default 255:255:255",
    }
    assert expected == data.keys(), (
        f"test failed: expected {expected} but got {data.keys()}"
    )


def test_v_colors_out_plain_output(vector_color_dataset):
    """Test v.colors.out command for plain output format."""
    session = vector_color_dataset
    data = gs.parse_command("v.colors.out", map="a", format="plain", env=session.env)
    validate_plain_text_output(data)


def test_v_colors_out_without_format_option(vector_color_dataset):
    """Test v.colors.out command without any format option."""
    session = vector_color_dataset
    data = gs.parse_command("v.colors.out", map="a", env=session.env)
    validate_plain_text_output(data)


def test_v_colors_out_with_p_flag(vector_color_dataset):
    """Test v.colors.out command with percentage values."""
    session = vector_color_dataset
    data = gs.parse_command("v.colors.out", map="a", flags="p", env=session.env)
    assert data
    assert len(data) == 8, "The output does not match the expected number of items (8)."
    expected = {
        "0% 0:191:191",
        "20% 0:255:0",
        "40% 255:255:0",
        "60% 255:127:0",
        "80% 191:127:63",
        "100% 200:200:200",
        "nv 255:255:255",
        "default 255:255:255",
    }
    assert expected == data.keys(), (
        f"test failed: expected {expected} but got {data.keys()}"
    )


def validate_common_json_structure(data):
    """Validate the common structure and content of the JSON output."""
    assert isinstance(data, dict), "Output data should be a dictionary."
    assert "table" in data, "Expected 'table' key in JSON output."
    assert isinstance(data["table"], list), "'table' should be a list of entries."
    assert len(data["table"]) == 6, (
        "The 'table' list length does not match the expected value of 6."
    )
    assert "nv" in data, "Expected 'nv' key in JSON output."
    assert "default" in data, "Expected 'default' key in JSON output."


def test_v_colors_out_json_with_default_option(vector_color_dataset):
    """Test v.colors.out command for JSON output format for default color option."""
    session = vector_color_dataset
    data = gs.parse_command("v.colors.out", map="a", format="json", env=session.env)
    validate_common_json_structure(data)
    expected = {
        "table": [
            {"value": 1, "color": "#00BFBF"},
            {"value": 20.8, "color": "#00FF00"},
            {"value": 40.6, "color": "#FFFF00"},
            {"value": 60.4, "color": "#FF7F00"},
            {"value": 80.2, "color": "#BF7F3F"},
            {"value": 100, "color": "#C8C8C8"},
        ],
        "nv": "#FFFFFF",
        "default": "#FFFFFF",
    }
    assert expected == data, f"test failed: expected {expected} but got {data}"


def test_v_colors_out_json_with_triplet_option(vector_color_dataset):
    """Test v.colors.out command for JSON output format for triplet color option."""
    session = vector_color_dataset
    data = gs.parse_command(
        "v.colors.out", map="a", format="json", color_format="triplet", env=session.env
    )
    validate_common_json_structure(data)
    expected = {
        "table": [
            {"value": 1, "color": "0:191:191"},
            {"value": 20.8, "color": "0:255:0"},
            {"value": 40.6, "color": "255:255:0"},
            {"value": 60.4, "color": "255:127:0"},
            {"value": 80.2, "color": "191:127:63"},
            {"value": 100, "color": "200:200:200"},
        ],
        "nv": "255:255:255",
        "default": "255:255:255",
    }
    assert expected == data, f"test failed: expected {expected} but got {data}"


def test_v_colors_out_json_with_rgb_option(vector_color_dataset):
    """Test v.colors.out command for JSON output format for rgb color option."""
    session = vector_color_dataset
    data = gs.parse_command(
        "v.colors.out",
        map="a",
        format="json",
        color_format="rgb",
        env=session.env,
    )
    validate_common_json_structure(data)
    expected = {
        "table": [
            {"value": 1, "color": "rgb(0, 191, 191)"},
            {"value": 20.8, "color": "rgb(0, 255, 0)"},
            {"value": 40.6, "color": "rgb(255, 255, 0)"},
            {"value": 60.4, "color": "rgb(255, 127, 0)"},
            {"value": 80.2, "color": "rgb(191, 127, 63)"},
            {"value": 100, "color": "rgb(200, 200, 200)"},
        ],
        "nv": "rgb(255, 255, 255)",
        "default": "rgb(255, 255, 255)",
    }
    assert expected == data, f"test failed: expected {expected} but got {data}"


def test_v_colors_out_json_with_hex_option(vector_color_dataset):
    """Test v.colors.out command for JSON output format for hex color option."""
    session = vector_color_dataset
    data = gs.parse_command(
        "v.colors.out",
        map="a",
        format="json",
        color_format="hex",
        env=session.env,
    )
    validate_common_json_structure(data)
    expected = {
        "table": [
            {"value": 1, "color": "#00BFBF"},
            {"value": 20.8, "color": "#00FF00"},
            {"value": 40.6, "color": "#FFFF00"},
            {"value": 60.4, "color": "#FF7F00"},
            {"value": 80.2, "color": "#BF7F3F"},
            {"value": 100, "color": "#C8C8C8"},
        ],
        "nv": "#FFFFFF",
        "default": "#FFFFFF",
    }
    assert expected == data, f"test failed: expected {expected} but got {data}"


def test_v_colors_out_json_with_hsv_option(vector_color_dataset):
    """Test v.colors.out command for JSON output format for hsv color option."""
    session = vector_color_dataset
    data = gs.parse_command(
        "v.colors.out",
        map="a",
        format="json",
        color_format="hsv",
        env=session.env,
    )
    validate_common_json_structure(data)
    expected = {
        "table": [
            {"value": 1, "color": "hsv(180, 100, 74)"},
            {"value": 20.8, "color": "hsv(120, 100, 100)"},
            {"value": 40.6, "color": "hsv(60, 100, 100)"},
            {"value": 60.4, "color": "hsv(29, 100, 100)"},
            {"value": 80.2, "color": "hsv(30, 67, 74)"},
            {"value": 100, "color": "hsv(0, 0, 78)"},
        ],
        "nv": "hsv(0, 0, 100)",
        "default": "hsv(0, 0, 100)",
    }
    assert expected == data, f"test failed: expected {expected} but got {data}"


@pytest.mark.parametrize("length", [GNAME_MAX, 10 * GNAME_MAX])
def test_v_colors_out_name_too_long(vector_color_dataset, length):
    """A name which does not fit with the terminating null byte is rejected

    The check is in Vect_read_colors(). v.colors reports that the map is not
    found before reaching it, so v.colors.out is used.
    """
    tools = Tools(session=vector_color_dataset)
    with pytest.raises(ToolError, match="is too long"):
        tools.v_colors_out(map="a" * length)
