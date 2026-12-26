import os
import sys
from contextlib import contextmanager
from pathlib import Path

import pytest

from grass.app import data


@pytest.fixture
def home(tmp_path, monkeypatch):
    home_dir = tmp_path / "home"
    home_dir.mkdir()
    monkeypatch.setenv("HOME", str(home_dir))
    monkeypatch.setenv("USERPROFILE", str(home_dir))
    return home_dir


def deny_listing(monkeypatch, directory):
    original_scandir = os.scandir

    def scandir(path):
        if Path(path) == directory:
            raise PermissionError(path)
        return original_scandir(path)

    monkeypatch.setattr(os, "scandir", scandir)


@pytest.mark.parametrize("parent", [".", "Documents"])
@pytest.mark.parametrize("name", ["grassdata", "GrassData", "my_grassdata_backup"])
def test_find_database(home, parent, name):
    database = home / parent / name
    database.mkdir(parents=True)

    assert data.get_possible_database_path() == str(database)


def order_listing(monkeypatch, reverse):
    original_scandir = os.scandir

    @contextmanager
    def scandir(path):
        with original_scandir(path) as entries:
            yield sorted(
                entries,
                key=lambda entry: (entry.name.lower(), entry.name),
                reverse=reverse,
            )

    monkeypatch.setattr(os, "scandir", scandir)


@pytest.mark.parametrize("parent", [".", "Documents"])
@pytest.mark.parametrize("reverse", [False, True])
def test_exact_database_precedes_partial(home, monkeypatch, parent, reverse):
    directory = home / parent
    database = directory / "GrassData"
    database.mkdir(parents=True)
    (directory / "a_grassdata_backup").mkdir()
    (directory / "z_grassdata_backup").mkdir()
    order_listing(monkeypatch, reverse)

    assert data.get_possible_database_path() == str(database)


@pytest.mark.parametrize("parent", [".", "Documents"])
@pytest.mark.parametrize("reverse", [False, True])
def test_partial_databases_are_ordered(home, monkeypatch, parent, reverse):
    directory = home / parent
    database = directory / "a_grassdata"
    database.mkdir(parents=True)
    (directory / "Z_grassdata").mkdir()
    order_listing(monkeypatch, reverse)

    assert data.get_possible_database_path() == str(database)


@pytest.mark.parametrize(
    ("first", "second"), [("GrassData", "grassdata"), ("A_grassdata", "a_grassdata")]
)
@pytest.mark.parametrize("reverse", [False, True])
def test_case_variants_are_ordered(home, monkeypatch, first, second, reverse):
    database = home / first
    database.mkdir()
    other = home / second
    if other.exists():
        pytest.skip("Case-insensitive file system")
    other.mkdir()
    order_listing(monkeypatch, reverse)

    assert data.get_possible_database_path() == str(database)


def test_partial_home_precedes_exact_documents(home):
    database = home / "grassdata_backup"
    database.mkdir()
    (home / "Documents" / "grassdata").mkdir(parents=True)

    assert data.get_possible_database_path() == str(database)


def test_matching_file_does_not_precede_directory(home):
    (home / "grassdata").touch()
    database = home / "grassdata_backup"
    database.mkdir()

    assert data.get_possible_database_path() == str(database)


def test_home_precedes_documents(home):
    database = home / "grassdata"
    database.mkdir()
    (home / "Documents" / "grassdata").mkdir(parents=True)

    assert data.get_possible_database_path() == str(database)


@pytest.mark.parametrize("parent", [".", "Documents"])
def test_ignore_matching_file(home, parent):
    directory = home / parent
    directory.mkdir(exist_ok=True)
    (directory / "grassdata").touch()

    assert data.get_possible_database_path() is None


@pytest.mark.parametrize("parent", [".", "Documents"])
def test_do_not_search_recursively(home, parent):
    (home / parent / "other" / "grassdata").mkdir(parents=True)

    assert data.get_possible_database_path() is None


def test_missing_documents(home):
    assert data.get_possible_database_path() is None


def test_documents_is_file(home):
    (home / "Documents").touch()

    assert data.get_possible_database_path() is None


@pytest.mark.parametrize("parent", [".", "Documents"])
def test_skip_unreadable_candidate(home, monkeypatch, parent):
    candidate = home / parent
    candidate.mkdir(exist_ok=True)
    deny_listing(monkeypatch, candidate)

    assert data.get_possible_database_path() is None


def test_search_documents_after_unreadable_home(home, monkeypatch):
    database = home / "Documents" / "grassdata"
    database.mkdir(parents=True)
    deny_listing(monkeypatch, home)

    assert data.get_possible_database_path() == str(database)


def test_existing_database_precedes_unreadable_documents(home, monkeypatch):
    database = home / "grassdata"
    database.mkdir()
    documents = home / "Documents"
    documents.mkdir()
    deny_listing(monkeypatch, documents)

    assert data.get_possible_database_path() == str(database)


@pytest.mark.parametrize(
    ("blocked_name", "database_name"),
    [("grassdata_unreadable", "grassdata"), ("grassdata", "grassdata_backup")],
)
def test_skip_unreadable_child(home, monkeypatch, blocked_name, database_name):
    blocked = home / blocked_name
    blocked.mkdir()
    database = home / database_name
    database.mkdir()
    original_scandir = os.scandir
    original_is_dir = os.DirEntry.is_dir

    @contextmanager
    def scandir(path):
        with original_scandir(path) as entries:
            yield sorted(entries, key=lambda entry: entry.name, reverse=True)

    def is_dir(entry, *, follow_symlinks=True):
        if entry.path == str(blocked):
            raise PermissionError(entry.path)
        return original_is_dir(entry, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(os, "scandir", scandir)
    monkeypatch.setattr(os.DirEntry, "is_dir", is_dir)

    assert data.get_possible_database_path() == str(database)


def test_error_while_advancing_iterator(home, monkeypatch):
    database = home / "Documents" / "grassdata"
    database.mkdir(parents=True)
    original_scandir = os.scandir

    def entries(path):
        if Path(path) == home:
            raise PermissionError(path)
        with original_scandir(path) as iterator:
            yield from iterator

    @contextmanager
    def scandir(path):
        yield entries(path)

    monkeypatch.setattr(os, "scandir", scandir)

    assert data.get_possible_database_path() == str(database)


def test_keep_match_before_listing_error(home, monkeypatch):
    database = home / "grassdata_backup"
    database.mkdir()
    (home / "Documents" / "grassdata").mkdir(parents=True)
    original_scandir = os.scandir

    def entries(path):
        with original_scandir(path) as iterator:
            for entry in iterator:
                if entry.path == str(database):
                    yield entry
                    raise PermissionError(path)

    @contextmanager
    def scandir(path):
        if Path(path) == home:
            yield entries(path)
        else:
            with original_scandir(path) as iterator:
                yield iterator

    monkeypatch.setattr(os, "scandir", scandir)

    assert data.get_possible_database_path() == str(database)


@pytest.mark.parametrize("target_type", ["directory", "file", "missing"])
def test_database_symlink(home, tmp_path, target_type):
    target = tmp_path / "target"
    if target_type == "directory":
        target.mkdir()
    elif target_type == "file":
        target.touch()
    link = home / "grassdata"
    try:
        link.symlink_to(target, target_is_directory=target_type == "directory")
    except (NotImplementedError, OSError):
        pytest.skip("Creating symbolic links is not supported")

    expected = str(link) if target_type == "directory" else None
    assert data.get_possible_database_path() == expected


@pytest.mark.skipif(sys.platform == "win32", reason="Unix home-directory fallback")
def test_fallback_after_unreadable_documents(home, monkeypatch):
    documents = home / "Documents"
    documents.mkdir()
    deny_listing(monkeypatch, documents)

    assert data.get_possible_database_path() is None
    database = data.create_database_directory()
    assert database == str(home / "grassdata")
    assert Path(database).is_dir()
    assert data.get_possible_database_path() == database
