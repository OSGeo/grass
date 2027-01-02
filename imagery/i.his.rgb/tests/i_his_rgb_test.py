# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests for i.his.rgb

i.his.rgb is the inverse of i.rgb.his. Both tools use the HLS color model
with all bands scaled to 0-255: hue 0-255 maps to 0-360 degrees, intensity
is lightness and saturation is HLS saturation.
"""

import pytest

OUTPUTS = ("out_red", "out_green", "out_blue")


def his_to_rgb(tools, hue, intensity, saturation, outputs=OUTPUTS):
    """Run i.his.rgb on maps given by r.mapcalc expressions"""
    for name, expression in (
        ("in_hue", hue),
        ("in_intensity", intensity),
        ("in_saturation", saturation),
    ):
        tools.r_mapcalc(expression=f"{name} = {expression}")
    tools.i_his_rgb(
        hue="in_hue",
        intensity="in_intensity",
        saturation="in_saturation",
        red=outputs[0],
        green=outputs[1],
        blue=outputs[2],
    )


def assert_constant(tools, name, value):
    """Check that a raster map has no nulls and only the given value"""
    stats = tools.r_univar(map=name, format="json")
    assert stats["null_cells"] == 0, name
    assert (stats["min"], stats["max"]) == (value, value), name


@pytest.mark.parametrize("hue", [0, 100, 200])
@pytest.mark.parametrize("intensity", [77, 128, 255])
def test_grayscale(tools, hue, intensity):
    """Saturation 0 gives R = G = B = intensity, whatever the hue"""
    his_to_rgb(tools, hue, intensity, 0)
    for name in OUTPUTS:
        assert_constant(tools, name, intensity)


@pytest.mark.parametrize(("hue", "saturation"), [(0, 0), (0, 255), (85, 128)])
def test_black(tools, hue, saturation):
    """Intensity 0 gives black at any hue and saturation"""
    his_to_rgb(tools, hue, 0, saturation)
    for name in OUTPUTS:
        assert_constant(tools, name, 0)


@pytest.mark.parametrize(("hue", "saturation"), [(0, 0), (0, 255), (170, 255)])
def test_white(tools, hue, saturation):
    """Intensity 255 gives white, also at full saturation (HLS model)"""
    his_to_rgb(tools, hue, 255, saturation)
    for name in OUTPUTS:
        assert_constant(tools, name, 255)


@pytest.mark.parametrize(
    ("hue", "intensity", "expected"),
    [
        # Hue 0, 85 and 170 are 0, 120 and 240 degrees. Intensity 128 is
        # slightly above 0.5, so the weak bands are 1 instead of 0.
        (0, 128, (255, 1, 1)),
        (85, 128, (1, 255, 1)),
        (170, 128, (1, 1, 255)),
        # Hue 255 is 360 degrees and wraps around to red.
        (255, 128, (255, 1, 1)),
        # Intensities below and above 0.5 use different formulas.
        (0, 64, (128, 0, 0)),
        (85, 64, (0, 128, 0)),
        (0, 192, (255, 129, 129)),
        # Hues between the primaries are interpolated.
        (43, 128, (252, 255, 1)),
        (128, 128, (1, 252, 255)),
        (213, 128, (255, 1, 252)),
    ],
)
def test_saturated_colors(tools, hue, intensity, expected):
    """Fully saturated hues give the expected colors"""
    his_to_rgb(tools, hue, intensity, 255)
    for name, value in zip(OUTPUTS, expected, strict=True):
        assert_constant(tools, name, value)


@pytest.mark.parametrize("null_band", ["hue", "intensity", "saturation"])
def test_null_propagation(tools, null_band):
    """A null in any input band gives null in all output bands"""
    inputs = {"hue": "0", "intensity": "128", "saturation": "0"}
    inputs[null_band] = f"if(row() == 1, null(), {inputs[null_band]})"
    his_to_rgb(tools, **inputs)
    for name in OUTPUTS:
        stats = tools.r_univar(map=name, format="json")
        assert stats["null_cells"] == 10, name
        assert stats["n"] == 90, name
        assert (stats["min"], stats["max"]) == (128, 128), name


def test_round_trip(tools):
    """i.rgb.his followed by i.his.rgb gives back the input colors

    Storing HLS in 8-bit bands loses precision. Running the same formulas
    outside GRASS on all 256^3 RGB colors gave a largest difference of 4 in
    any band, which is the tolerance used here. The first row is gray to
    cover the achromatic case.
    """
    for band, seed in (("red", 1), ("green", 2), ("blue", 3)):
        tools.r_mapcalc(
            expression=f"{band} = if(row() == 1, col() * 25, rand(0, 256))",
            seed=seed,
        )
    tools.i_rgb_his(
        red="red",
        green="green",
        blue="blue",
        hue="hue",
        intensity="intensity",
        saturation="saturation",
    )
    tools.i_his_rgb(
        hue="hue",
        intensity="intensity",
        saturation="saturation",
        red="red_2",
        green="green_2",
        blue="blue_2",
    )
    for band in ("red", "green", "blue"):
        tools.r_mapcalc(expression=f"{band}_diff = abs({band}_2 - {band})")
        stats = tools.r_univar(map=f"{band}_diff", format="json")
        assert stats["null_cells"] == 0, band
        assert stats["max"] <= 4, band
