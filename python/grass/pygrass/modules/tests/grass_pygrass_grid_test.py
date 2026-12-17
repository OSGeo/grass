"""Test main functions of PyGRASS GridModule"""

from __future__ import annotations

import gc
import multiprocessing
import os
import tempfile
from typing import TYPE_CHECKING

import pytest

import grass.script as gs
from grass.grassdb.create import create_mapset
from grass.pygrass.modules.grid import GridModule
from grass.pygrass.modules.grid.grid import _release_markers

if TYPE_CHECKING:
    from collections.abc import Mapping


def max_processes() -> int:
    """Get max useful number of parallel processes to run"""
    return min(multiprocessing.cpu_count(), 4)


def run_grid_module(
    environ: Mapping[str, str],
    name: str,
    *,
    run_kwargs: dict[str, object],
    **kwargs: object,
) -> None:
    """Create and run a GridModule

    This is a module-level function so that it can be pickled when the start
    method is "spawn" or "forkserver". The environment is passed explicitly
    because a forkserver process keeps the environment from when it was
    started, so it does not see the session of the current test.
    """
    os.environ.clear()
    os.environ.update(environ)
    GridModule(name, **kwargs).run(**run_kwargs)


@pytest.fixture(autouse=True)
def importable_test_module(
    monkeypatch: pytest.MonkeyPatch, pytestconfig: pytest.Config
) -> None:
    """Make this module importable by name in spawn and forkserver workers

    With --import-mode=importlib, pytest imports this module by its path
    relative to the root directory without adding the root to sys.path,
    so a worker could not import it to get the target function.
    """
    monkeypatch.syspath_prepend(str(pytestconfig.rootpath))


# GridModule uses C libraries which can easily initialize only once
# and thus can't easily change location/mapset, so we use a subprocess
# to separate individual GridModule calls.
def run_in_subprocess(
    name: str,
    run_kwargs: dict[str, object] | None = None,
    *,
    succeeds: bool = True,
    **kwargs: object,
) -> None:
    """Run GridModule with the given arguments in a separate process

    The process is expected to succeed unless *succeeds* is false.
    """
    process = multiprocessing.Process(
        target=run_grid_module,
        args=(os.environ.copy(), name),
        kwargs={"run_kwargs": run_kwargs or {}, **kwargs},
    )
    process.start()
    process.join()
    assert (process.exitcode == 0) == succeeds


@pytest.mark.needs_solo_run
@pytest.mark.parametrize("processes", [*range(1, max_processes() + 1), None, 0, -1])
def test_processes(tmp_path, processes):
    """Check that running with multiple processes works"""
    project = tmp_path / "test"
    gs.create_project(project)
    with gs.setup.init(project):
        gs.run_command("g.region", s=0, n=50, w=0, e=50, res=1)

        surface = "surface"
        gs.run_command("r.surf.fractal", output=surface)

        run_in_subprocess(
            "r.slope.aspect",
            width=10,
            height=5,
            overlap=2,
            processes=processes,
            elevation=surface,
            slope="slope",
            aspect="aspect",
        )

        info = gs.raster_info("slope")
        assert info["min"] > 0


# @pytest.mark.parametrize("split", [False])  # True does not work.


@pytest.mark.parametrize("width", [5, 10, 50])  # None does not work.
@pytest.mark.parametrize("height", [5, 10, 50])
def test_tiling_schemes(tmp_path, width, height):
    """Check that different shapes of tiles work"""
    project = tmp_path / "test"
    gs.create_project(project)
    with gs.setup.init(project):
        gs.run_command("g.region", s=0, n=50, w=0, e=50, res=1)

        surface = "surface"
        gs.run_command("r.surf.fractal", output=surface)

        run_in_subprocess(
            "r.slope.aspect",
            width=width,
            height=height,
            overlap=2,
            processes=max_processes(),
            elevation=surface,
            slope="slope",
            aspect="aspect",
        )

        info = gs.raster_info("slope")
        assert info["min"] > 0


@pytest.mark.parametrize("overlap", [0, 1, 2, 5])
def test_overlaps(tmp_path, overlap):
    """Check that overlap accepts different values"""
    project = tmp_path / "test"
    gs.create_project(project)
    with gs.setup.init(project):
        gs.run_command("g.region", s=0, n=50, w=0, e=50, res=1)
        surface = "surface"
        gs.run_command("r.surf.fractal", output=surface)

        run_in_subprocess(
            "r.slope.aspect",
            width=10,
            height=5,
            overlap=overlap,
            processes=max_processes(),
            elevation=surface,
            slope="slope",
            aspect="aspect",
        )

        info = gs.raster_info("slope")
        assert info["min"] > 0


@pytest.mark.parametrize("clean", [True, False])
@pytest.mark.parametrize("surface", ["surface", "non_exist_surface"])
def test_cleans(tmp_path, clean, surface):
    """Check that temporary mapsets are cleaned when appropriate"""
    project = tmp_path / "test"
    mapset_prefix = "abc"
    gs.create_project(project)
    with gs.setup.init(project):
        gs.run_command("g.region", s=0, n=50, w=0, e=50, res=1)
        if surface == "surface":
            gs.run_command("r.surf.fractal", output=surface)

        run_in_subprocess(
            "r.slope.aspect",
            width=10,
            height=5,
            overlap=0,
            processes=max_processes(),
            elevation=surface,
            slope="slope",
            aspect="aspect",
            mapset_prefix=mapset_prefix,
            run_kwargs={"clean": clean},
            # A missing input map makes the module fail.
            succeeds=surface == "surface",
        )

        prefixed = 0
        for item in project.iterdir():
            if item.is_dir():
                if clean:
                    # We know right away something is wrong.
                    assert not item.name.startswith(mapset_prefix), "Mapset not cleaned"
                else:
                    # We need to see if there is at least one prefixed mapset.
                    prefixed += int(item.name.startswith(mapset_prefix))
        if not clean:
            assert prefixed, "Not even one prefixed mapset"


@pytest.mark.parametrize("debug", [False, True])
@pytest.mark.parametrize("clean", [True, False])
def test_mapset_ownership(tmp_path, debug, clean):
    """Only tiles created by this run are eligible for cleanup."""
    project = tmp_path / "test"
    gs.create_project(project)
    existing = ["grid_unrelated", "grid_000_000"]
    for name in existing:
        create_mapset(tmp_path, project.name, name)
        (project / name / "sentinel").write_text(name)

    with gs.setup.init(project) as session:
        gs.run_command("g.region", s=0, n=10, w=0, e=20, res=1, env=session.env)
        run_in_subprocess(
            "r.surf.fractal",
            width=10,
            height=10,
            processes=2,
            output="surface",
            mapset_prefix="grid",
            debug=debug,
            run_kwargs={"clean": clean},
        )
        assert gs.raster_info("surface", env=session.env)["cols"] == "20"

    for name in existing:
        assert (project / name / "sentinel").read_text() == name
    assert (project / "grid_000_001").is_dir() == (not clean)


@pytest.mark.parametrize("clean", [True, False])
def test_worker_setup_failure(tmp_path, monkeypatch, clean):
    """Track partially initialized tiles even when the worker raises."""
    project = tmp_path / "test"
    gs.create_project(project)
    # An uppercase directory makes the worker try to copy it as a file.
    (project / "PERMANENT" / "BROKEN").mkdir()
    # Keep the failed worker's temporary GISRC in the test directory.
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    with gs.setup.init(project):
        run_in_subprocess(
            "r.surf.fractal",
            width=1,
            height=1,
            processes=1,
            output="surface",
            mapset_prefix="grid",
            run_kwargs={"patch": False, "clean": clean},
            succeeds=False,
        )

    assert (project / "grid_000_000").exists() == (not clean)
    assert not list(project.rglob(".grid_*"))


@pytest.mark.parametrize("existing", [True, False])
def test_move_cleanup(tmp_path, existing):
    """Clean temporary mapsets only in the project where they were created."""
    project = tmp_path / "test"
    destination = tmp_path / "destination"
    gs.create_project(project)
    create_mapset(tmp_path, project.name, "grid_000_000")
    if existing:
        gs.create_project(destination)
        create_mapset(tmp_path, destination.name, "grid_other")

    with gs.setup.init(project):
        run_in_subprocess(
            "r.surf.fractal",
            width=1,
            height=1,
            processes=1,
            output="surface",
            mapset_prefix="grid",
            move=str(destination),
            run_kwargs={"patch": False},
        )

    assert (project / "grid_000_000" / "WIND").is_file()
    assert not (destination / "grid_000_000").exists()
    assert (destination / "PERMANENT").is_dir() == existing
    assert (destination / "grid_other").is_dir() == existing


def test_marker_release_owner(tmp_path):
    """A process inheriting the owner's records must leave all markers alone."""
    tile = tmp_path / ".grid_tile"
    move = tmp_path / ".grid_move"
    tile.touch()
    move.touch()
    _release_markers(os.getppid(), {tile}, {move})
    assert tile.is_file()
    assert move.is_file()


def test_marker_release_symlinks(tmp_path):
    """Leave symlinks and their targets intact when releasing markers."""
    foreign = tmp_path / "foreign"
    foreign.mkdir()
    target = foreign / ".grid_marker"
    target.touch()
    tile = tmp_path / "tile"
    marker = tmp_path / ".grid_link"
    try:
        tile.symlink_to(foreign, target_is_directory=True)
        marker.symlink_to(target)
    except OSError as error:
        pytest.skip(f"Cannot create symlinks on this system: {error}")

    _release_markers(os.getpid(), {tile / target.name, marker}, set())
    assert tile.is_symlink()
    assert marker.is_symlink()
    assert target.is_file()


def check_retained_tiles(environ, project, move, explicit_cleanup):
    """Exercise repeated runs and finalization in an isolated GRASS process."""
    os.environ.clear()
    os.environ.update(environ)
    destination = move or project
    grid = GridModule(
        "r.surf.fractal",
        width=10,
        height=10,
        processes=1,
        output="surface",
        mapset_prefix="grid",
        move=str(move) if move else None,
    )
    first = destination / "grid_000_000"
    second = destination / "grid_000_001"
    grid.run(patch=False, clean=False)
    grid.start_col = 1
    grid.run(patch=False, clean=False)
    for tile in (first, second):
        assert len(list(tile.glob(".grid_*"))) == 1

    if move:
        for name in ("PERMANENT", "work"):
            assert len(list((move / name).glob(".grid_*"))) == 1
    if not move or explicit_cleanup:
        grid.start_col = 2
        grid.run(patch=False, clean=True)
        assert not (destination / "grid_000_002").exists()
        assert first.is_dir()
        assert second.is_dir()

    if explicit_cleanup:
        grid.clean_location()
        assert not first.exists()
        assert not second.exists()
    else:
        (first / ".grid_foreign").touch()
    del grid
    gc.collect()


@pytest.mark.parametrize("explicit_cleanup", [True, False])
@pytest.mark.parametrize("move", [True, False])
def test_retained_tiles(tmp_path, move, explicit_cleanup):
    """Only explicit cleanup removes retained tiles, including those from prior runs."""
    project = tmp_path / "test"
    gs.create_project(project)
    create_mapset(tmp_path, project.name, "work")
    destination = tmp_path / "destination" if move else project
    with gs.setup.init(project / "work") as session:
        gs.run_command("g.region", s=0, n=10, w=0, e=10, res=1, env=session.env)
        process = multiprocessing.Process(
            target=check_retained_tiles,
            args=(
                os.environ.copy(),
                project,
                destination if move else None,
                explicit_cleanup,
            ),
        )
        process.start()
        process.join()
        assert process.exitcode == 0

    for name in ("PERMANENT", "work"):
        if move and explicit_cleanup:
            assert not (destination / name).exists()
        else:
            assert (destination / name / "WIND").is_file()
    if explicit_cleanup:
        assert not list(destination.rglob(".grid_*"))
    else:
        first = destination / "grid_000_000"
        assert (first / "WIND").is_file()
        assert (destination / "grid_000_001" / "WIND").is_file()
        assert list(destination.rglob(".grid_*")) == [first / ".grid_foreign"]


@pytest.mark.parametrize("patch_backend", [None, "r.patch", "RasterRow"])
def test_patching_backend(tmp_path, patch_backend):
    """Check patching backend works"""
    project = tmp_path / "test"
    gs.create_project(project)
    with gs.setup.init(project):
        gs.run_command("g.region", s=0, n=50, w=0, e=50, res=1)

        points = "points"
        reference = "reference"
        gs.run_command("v.random", output=points, npoints=100)
        gs.run_command(
            "v.to.rast", input=points, output=reference, type="point", use="cat"
        )

        run_in_subprocess(
            "v.to.rast",
            width=10,
            height=5,
            overlap=0,
            patch_backend=patch_backend,
            processes=max_processes(),
            input=points,
            output="output",
            type="point",
            use="cat",
        )

        mean_ref = float(gs.parse_command("r.univar", map=reference, flags="g")["mean"])
        mean = float(gs.parse_command("r.univar", map="output", flags="g")["mean"])
        assert abs(mean - mean_ref) < 0.0001


@pytest.mark.parametrize(
    ("width", "height", "processes"),
    [
        (None, None, max_processes()),
        (10, None, max_processes()),
        (None, 5, max_processes()),
    ],
)
def test_tiling(tmp_path, width, height, processes):
    """Check auto adjusted tile size based on processes"""
    project = tmp_path / "test"
    gs.create_project(project)
    with gs.setup.init(project):
        gs.run_command("g.region", s=0, n=50, w=0, e=50, res=1)

        surface = "surface"
        gs.run_command("r.surf.fractal", output=surface)

        run_in_subprocess(
            "r.slope.aspect",
            width=width,
            height=height,
            overlap=2,
            processes=processes,
            elevation=surface,
            slope="slope",
            aspect="aspect",
        )

        info = gs.raster_info("slope")
        assert info["min"] > 0


@pytest.mark.needs_solo_run
@pytest.mark.parametrize(
    ("processes", "backend"),
    [
        (1, "RasterRow"),
        (9, "RasterRow"),
        (9, "r.patch"),
        (10, "RasterRow"),
        (10, "r.patch"),
    ],
)
def test_patching_error(tmp_path, processes, backend):
    """Check auto adjusted tile size based on processes"""
    project = tmp_path / "test"
    gs.create_project(project)
    with gs.setup.init(project):
        gs.run_command("g.region", s=0, n=10, w=0, e=10, res=0.1)
        surface = "fractal"

        run_in_subprocess(
            "r.surf.fractal",
            overlap=0,
            processes=processes,
            output=surface,
            patch_backend=backend,
            debug=True,
        )

        info = gs.parse_command("r.univar", flags="g", map=surface)
        assert int(info["null_cells"]) == 0
