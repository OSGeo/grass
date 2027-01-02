# SPDX-FileCopyrightText: 2027 GRASS Development Team
# SPDX-License-Identifier: GPL-2.0-or-later

"""Tests for wxGUI settings persistence in core.settings."""

import os
from pathlib import Path

import pytest

pytest.importorskip("wx")


@pytest.fixture
def core_settings(gui_session, wx_app, tmp_path, monkeypatch):
    """Import core.settings with an isolated GRASS_CONFIG_DIR and clean env."""
    config_dir = tmp_path / "grass_config"
    config_dir.mkdir()
    monkeypatch.setenv("GRASS_CONFIG_DIR", str(config_dir))

    saved_env = {key: os.environ.get(key) for key in ("GRASS_FONT", "GRASS_ENCODING")}
    try:
        from core import settings  # noqa: PLC0415

        yield settings
    finally:
        for key, value in saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def test_save_to_file_creates_missing_parents_and_reloads(
    core_settings, tmp_path, monkeypatch
):
    """SaveToFile creates missing parent directories and persists updates."""
    nested_dir = tmp_path / "Library" / "GRASS" / "GRASS8"
    monkeypatch.setattr(core_settings, "GetSettingsPath", lambda: str(nested_dir))

    settings = core_settings.Settings()
    expected = str(nested_dir / "wx.json")
    assert settings.SaveToFile() == expected

    settings.Set(group="manager", key="askOnQuit", subkey="enabled", value=False)
    assert settings.SaveToFile() == expected

    reloaded = core_settings.Settings()
    assert reloaded.Get(group="manager", key="askOnQuit", subkey="enabled") is False


def test_save_to_file_with_fresh_grass_config_dir(core_settings, tmp_path):
    """SaveToFile works when GRASS_CONFIG_DIR points to a fresh directory."""
    settings = core_settings.Settings()
    saved = settings.SaveToFile()

    assert saved == settings.filePath
    saved_path = Path(saved)
    assert saved_path.is_file()
    assert saved_path.is_relative_to(tmp_path / "grass_config")


def test_save_to_file_reports_mkdir_error(
    core_settings, gui_errors, tmp_path, monkeypatch
):
    """SaveToFile reports an error and returns None when mkdir fails."""
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory", encoding="utf-8")
    monkeypatch.setattr(
        core_settings, "GetSettingsPath", lambda: str(blocker / "GRASS" / "GRASS8")
    )

    result = core_settings.Settings().SaveToFile()

    assert result is None
    assert len(gui_errors) == 1
    assert "Unable to create settings directory" in str(gui_errors[0])
    gui_errors.clear()
