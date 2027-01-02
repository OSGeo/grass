"""Tests for the category labels and title of the r.proj output map."""

import os
from io import StringIO

import pytest

import grass.script as gs
from grass.tools import Tools

SRC_PROJECT = "src4326"
INPUT = "classes"
TITLE = "Land classes"
LABELS = {1: "forest", 2: "water", 3: "urban"}


@pytest.fixture(scope="module")
def session_with_labels(tmp_path_factory):
    """Session in EPSG:3857 with a labelled CELL raster in a source project."""
    gisdbase = tmp_path_factory.mktemp("rproj_categories")
    gs.create_project(gisdbase / SRC_PROJECT, epsg="4326")
    with gs.setup.init(gisdbase / SRC_PROJECT, env=os.environ.copy()) as session:
        tools = Tools(session=session)
        tools.g_region(n=41, s=40, w=-100, e=-99, rows=30, cols=30)
        tools.r_mapcalc(expression=f"{INPUT} = 1 + (row() + col()) % 3")
        rules = "".join(f"{value}:{label}\n" for value, label in LABELS.items())
        tools.r_category(map=INPUT, separator=":", rules=StringIO(rules))
        tools.r_support(map=INPUT, title=TITLE)
    gs.create_project(gisdbase / "dst3857", epsg="3857")
    with gs.setup.init(gisdbase / "dst3857", env=os.environ.copy()) as session:
        tools = Tools(session=session)
        bounds = tools.r_proj(
            project=SRC_PROJECT,
            mapset="PERMANENT",
            input=INPUT,
            flags="p",
            format="json",
        ).json
        tools.g_region(
            n=bounds["north"],
            s=bounds["south"],
            e=bounds["east"],
            w=bounds["west"],
            rows=bounds["rows"],
            cols=bounds["cols"],
        )
        yield session


def reproject(session, method):
    """Reproject the labelled raster with the given method."""
    tools = Tools(session=session)
    output = f"{INPUT}_{method}"
    tools.r_proj(
        project=SRC_PROJECT,
        mapset="PERMANENT",
        input=INPUT,
        output=output,
        method=method,
    )
    return tools, output


def test_nearest_keeps_labels_and_title(session_with_labels):
    """With method=nearest, the output gets the input labels and title."""
    tools, output = reproject(session_with_labels, "nearest")
    categories = tools.r_category(map=output, format="json").json
    assert {item["category"]: item["label"] for item in categories} == LABELS
    info = tools.r_info(map=output, flags="e", format="json").json
    assert info["title"] == TITLE


def test_interpolation_has_no_labels(session_with_labels):
    """With an interpolation method, the output gets no labels."""
    tools, output = reproject(session_with_labels, "bilinear")
    categories = tools.r_category(map=output, values=list(LABELS), format="json").json
    assert [item["label"] for item in categories] == [None] * len(LABELS)
