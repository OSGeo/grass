"""Regression tests for nearest-source propagation in r.grow.distance (#8553)."""

import math
import os

import pytest

import grass.script as gs


@pytest.fixture
def xy_env(tmp_path):
    """Use a disposable XY project with unit cells."""
    gs.create_project(tmp_path, "xy")
    with gs.setup.init(tmp_path / "xy" / "PERMANENT", env=os.environ.copy()) as session:
        gs.run_command("g.region", n=10, s=0, e=10, w=0, res=1, env=session.env)
        yield session.env


def create_sources(xy_env):
    gs.mapcalc(
        "src = if(row() == 1 && col() == 1, 1, "
        "if(row() == 5 && col() == 2, 2, "
        "if(row() == 7 && col() == 3, 3, null())))",
        env=xy_env,
    )


def read_grid(name, env):
    """Read the small test grid in north-to-south order."""
    data = gs.read_command("r.out.ascii", input=name, flags="h", env=env)
    return [line.split() for line in data.splitlines() if line.strip()]


@pytest.mark.parametrize("metric", ["euclidean", "squared"])
@pytest.mark.parametrize("ewres", [1, 2])
def test_nearest_source(xy_env, metric, ewres):
    """Compare each cell with exhaustive search, including ties."""
    gs.run_command("g.region", e=10 * ewres, cols=10, env=xy_env)
    sources = [(1, 1), (5, 2), (7, 3)]
    create_sources(xy_env)
    gs.run_command(
        "r.grow.distance",
        input="src",
        distance="dist",
        value="nearest",
        metric=metric,
        env=xy_env,
    )
    distances = read_grid("dist", xy_env)
    values = read_grid("nearest", xy_env)
    for row in range(10):
        for col in range(10):
            squared, value = min(
                ((row + 1 - r) ** 2 + ((col + 1 - c) * ewres) ** 2, index)
                for index, (r, c) in enumerate(sources, start=1)
            )
            expected = math.sqrt(squared) if metric == "euclidean" else squared
            assert float(distances[row][col]) == pytest.approx(expected)
            assert float(values[row][col]) == value


def test_grow_includes_nearest_cell(xy_env):
    """The northeast cell is sqrt(80) cells away, not 9."""
    create_sources(xy_env)
    gs.run_command("r.grow", input="src", output="grown", radius=8.95, env=xy_env)
    assert float(read_grid("grown", xy_env)[0][9]) == 2


def test_value_ties(xy_env):
    """Prefer north over west, and west over east within a row."""
    gs.mapcalc(
        "src = if(row() == 1 && col() == 2, 10, "
        "if(row() == 2 && col() == 1, 20, "
        "if(row() == 2 && col() == 3, 30, null())))",
        env=xy_env,
    )
    gs.run_command("r.grow.distance", input="src", value="nearest", env=xy_env)
    values = read_grid("nearest", xy_env)
    assert float(values[1][1]) == 10
    assert float(values[2][1]) == 20
