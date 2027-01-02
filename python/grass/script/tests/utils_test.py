"""Test functions in grass.script.utils"""

from __future__ import annotations

import locale
import multiprocessing
import os
import sys
from typing import TYPE_CHECKING

import pytest

import grass.script as gs
from grass.script import utils as gutils

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path


def test_named_separators():
    """Check that named separators are recognized and correctly evaluated"""
    assert gs.separator("pipe") == "|"
    assert gs.separator("comma") == ","
    assert gs.separator("space") == " "
    assert gs.separator("tab") == "\t"
    assert gs.separator("newline") == "\n"


def test_backslash_separators():
    """Check that separators specified as an escape sequence are correctly evaluated"""
    assert gs.separator(r"\t") == "\t"
    assert gs.separator(r"\n") == "\n"


def test_unrecognized_separator():
    """Check that unknown strings are just passed through"""
    assert gs.separator("apple") == "apple"


@pytest.mark.parametrize(
    ("dms", "expected"),
    [
        ("26:45:30", 26.758333333333333),
        ("+26:45:30", 26.758333333333333),
        ("-26:45:30", -26.758333333333333),
        ("26:45:30N", 26.758333333333333),
        ("26:45:30E", 26.758333333333333),
        ("26:45:30S", -26.758333333333333),
        ("26:45:30W", -26.758333333333333),
        ("-0:30:0", -0.5),
        ("12.5", 12.5),
        ("-12.5", -12.5),
    ],
)
def test_float_or_dms(dms, expected):
    """Check that sign and hemisphere letters are applied to the whole value"""
    assert gs.float_or_dms(dms) == pytest.approx(expected)


def test_float_or_dms_empty():
    """Check that an empty string is reported as an invalid value"""
    with pytest.raises(ValueError, match="could not convert"):
        gs.float_or_dms("")


def test_KeyValue_keys():
    """Check that KeyValue class works like a Dict"""
    kv = gs.KeyValue()
    kv["key1"] = "value1"
    kv["key2"] = "value2"

    assert kv["key1"] == "value1"
    assert kv["key2"] == "value2"

    # Raises KeyError for non-existing keys
    with pytest.raises(KeyError):
        _ = kv["non_existing_key"]


def test_KeyValue_values():
    """Check that keys of KeyValue class can be accessed as attributes"""
    kv = gs.KeyValue()
    kv["key1"] = "value1"
    kv["key2"] = "value2"

    assert kv.key1 == "value1"
    assert kv.key2 == "value2"

    # Raises AttributeError for non-existing attribute
    with pytest.raises(AttributeError):
        _ = kv.non_existing_attribute


def test_resolve_nprocs(monkeypatch):
    """Check G_OPT_M_NPROCS resolution: positive as-is, 0 = all, negative reserves."""
    monkeypatch.setattr(gutils, "available_cpus", lambda: 8)
    assert gs.resolve_nprocs(1) == 1
    assert gs.resolve_nprocs(4) == 4
    assert gs.resolve_nprocs("3") == 3
    assert gs.resolve_nprocs(0) == 8
    assert gs.resolve_nprocs(-2) == 6
    assert gs.resolve_nprocs(-10) == 1
    for nprocs in ("not-a-number", "2x", "50%", "2.5"):
        with pytest.raises(ValueError, match="invalid literal for int"):
            gs.resolve_nprocs(nprocs)
    for nprocs in (2.5, 2.0):
        with pytest.raises(ValueError, match="must be an integer"):
            gs.resolve_nprocs(nprocs)


def test_resolve_nprocs_from_gisenv(empty_session):
    """None takes NPROCS from g.gisenv, or is 0 when NPROCS is not set

    As with the nprocs option of tools, a value given explicitly, 0
    included, is used instead of NPROCS.
    """
    env = empty_session.env
    assert gs.resolve_nprocs(None, env=env) == gs.resolve_nprocs(0)
    gs.run_command("g.gisenv", set="NPROCS=3", env=env)
    assert gs.resolve_nprocs(None, env=env) == 3
    assert gs.resolve_nprocs(2, env=env) == 2
    assert gs.resolve_nprocs(0, env=env) == gs.resolve_nprocs(0)
    for nprocs in (-1, 0):
        gs.run_command("g.gisenv", set=f"NPROCS={nprocs}", env=env)
        assert gs.resolve_nprocs(None, env=env) == gs.resolve_nprocs(nprocs)


def write_environ_value(path: Path) -> None:
    """Write a variable from the environment to a file (worker process target)"""
    path.write_text(os.environ["GRASS_TEST_ENVIRON_PROCESS"])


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


# Fork is unsafe on macOS, which is why spawn is the default there.
START_METHODS = [
    method
    for method in multiprocessing.get_all_start_methods()
    if not (method == "fork" and sys.platform == "darwin")
]


@pytest.fixture(params=START_METHODS)
def start_method(request: pytest.FixtureRequest) -> Iterator[str]:
    """Set each available multiprocessing start method as the default"""
    original = multiprocessing.get_start_method(allow_none=True)
    multiprocessing.set_start_method(request.param, force=True)
    yield request.param
    multiprocessing.set_start_method(original, force=True)


def test_environ_process_sees_current_environment(
    start_method: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Worker gets the current environment with any start method

    With forkserver, a worker would otherwise get the environment from the time
    the fork server was started, so start it with a different value first.
    """
    for value in ("first", "second"):
        monkeypatch.setenv("GRASS_TEST_ENVIRON_PROCESS", value)
        path = tmp_path / value
        process = gutils._environ_process(write_environ_value, (path,))
        process.start()
        process.join()
        assert process.exitcode == 0
        assert path.read_text() == value


@pytest.mark.parametrize("method", START_METHODS)
def test_environ_process_uses_given_context(
    method: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Worker is started with the given context, not the default one"""
    monkeypatch.setenv("GRASS_TEST_ENVIRON_PROCESS", "value")
    ctx = multiprocessing.get_context(method)
    path = tmp_path / "result"
    process = gutils._environ_process(write_environ_value, (path,), ctx)
    # The type stubs miss Process in BaseContext.
    assert isinstance(process, ctx.Process)  # type: ignore[attr-defined]  # ty: ignore[missing-attribute]
    process.start()
    process.join()
    assert process.exitcode == 0
    assert path.read_text() == "value"


@pytest.mark.parametrize(
    "name", ["and", "AND", "aNd", "or", "OR", "Or", "not", "NOT", "nOt"]
)
def test_legalize_vector_name_keywords(name):
    """Escape SQL keywords regardless of case, preserving the original case."""
    assert gs.legalize_vector_name(name) == f"{name}_"


@pytest.mark.parametrize(
    "name", ["my_map", "My_Map", "AND_", "border", "NOTable", "sand"]
)
def test_legalize_vector_name_valid(name):
    """Preserve valid names, including names containing SQL keywords."""
    assert gs.legalize_vector_name(name) == name


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (b"text", b"text"),
        ("text", b"text"),
        (b"\xff\xfe\xfd", b"\xff\xfe\xfd"),
    ],
)
def test_encode(value, expected):
    """Check that encode converts str to bytes and leaves bytes untouched."""
    assert gutils.encode(value) == expected


@pytest.mark.parametrize("locale_encoding", ["UTF-8", ""])
def test_encode_non_ascii_utf8(monkeypatch, locale_encoding):
    """Check that encode encodes non-ASCII text to UTF-8 (including empty fallback)."""
    monkeypatch.setattr(locale, "getencoding", lambda: locale_encoding)
    assert (
        gutils.encode("Příšerný kůň")
        == b"P\xc5\x99\xc3\xad\xc5\xa1ern\xc3\xbd k\xc5\xaf\xc5\x88"
    )


def test_encode_ascii_locale(monkeypatch):
    """Check that encode respects an ASCII locale and leaves bytes untouched."""
    monkeypatch.setattr(locale, "getencoding", lambda: "ascii")
    assert gutils.encode(b"\xff\xfe\xfd") == b"\xff\xfe\xfd"
    with pytest.raises(UnicodeEncodeError):
        gutils.encode("Příšerný kůň")
    assert (
        gutils.encode("Příšerný kůň", encoding="utf-8")
        == b"P\xc5\x99\xc3\xad\xc5\xa1ern\xc3\xbd k\xc5\xaf\xc5\x88"
    )


@pytest.mark.parametrize("value", [1234567890, 12345.6789, None])
def test_encode_invalid_type(value):
    """Check that encode raises TypeError for non-text inputs."""
    with pytest.raises(TypeError):
        gutils.encode(value)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (b"text", "text"),
        ("text", "text"),
        ("Příšerný kůň", "Příšerný kůň"),
    ],
)
def test_decode(value, expected):
    """Check that decode converts bytes to str and leaves str untouched."""
    assert gutils.decode(value) == expected


@pytest.mark.parametrize("locale_encoding", ["UTF-8", ""])
def test_decode_non_ascii_utf8(monkeypatch, locale_encoding):
    """Check that decode decodes UTF-8 bytes (including empty locale fallback)."""
    monkeypatch.setattr(locale, "getencoding", lambda: locale_encoding)
    assert (
        gutils.decode(b"P\xc5\x99\xc3\xad\xc5\xa1ern\xc3\xbd k\xc5\xaf\xc5\x88")
        == "Příšerný kůň"
    )


def test_decode_ascii_locale(monkeypatch):
    """Check that decode respects an ASCII locale and leaves str untouched."""
    monkeypatch.setattr(locale, "getencoding", lambda: "ascii")
    assert gutils.decode("Příšerný kůň") == "Příšerný kůň"
    with pytest.raises(UnicodeDecodeError):
        gutils.decode(b"P\xc5\x99\xc3\xad\xc5\xa1ern\xc3\xbd k\xc5\xaf\xc5\x88")
    assert (
        gutils.decode(
            b"P\xc5\x99\xc3\xad\xc5\xa1ern\xc3\xbd k\xc5\xaf\xc5\x88",
            encoding="utf-8",
        )
        == "Příšerný kůň"
    )


@pytest.mark.parametrize("value", [1234567890, 12345.6789, None])
def test_decode_invalid_type(value):
    """Check that decode raises TypeError for non-text inputs."""
    with pytest.raises(TypeError):
        gutils.decode(value)
