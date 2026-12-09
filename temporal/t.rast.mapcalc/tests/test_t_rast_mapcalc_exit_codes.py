"""Test how t.rast.mapcalc evaluates the exit codes of the parallel tools.

SPDX-FileCopyrightText: 2026 GRASS Development Team
SPDX-License-Identifier: GPL-2.0-or-later
"""

import os

import pytest

import grass.script as gs
import grass.temporal as tgis


class FakeProcess:
    """Process which has already finished with the given exit code."""

    def __init__(self, exitcode):
        self.exitcode = exitcode

    def wait(self):
        return self.exitcode


@pytest.mark.parametrize(
    "exitcodes",
    [
        [1, 0, 0],
        [0, 0, 1],
        # Failures with a different sign must not cancel each other out.
        [1, -1, 0],
        [0, 0, -9],
    ],
)
@pytest.mark.parametrize("nprocs", [2, 3])
def test_failed_tool_is_reported(
    mapcalc_session, monkeypatch, capfd, exitcodes, nprocs
):
    """A nonzero exit code is a failure in a full and in the last, partial batch."""
    # tgis reads the session from os.environ.
    for key, value in mapcalc_session.env.items():
        if os.environ.get(key) != value:
            monkeypatch.setenv(key, value)
    tgis.init()
    codes = iter(exitcodes)
    monkeypatch.setattr(
        gs, "start_command", lambda *args, **kwargs: FakeProcess(next(codes))
    )
    # The temporal message interface exits on a fatal error.
    with pytest.raises(SystemExit):
        tgis.dataset_mapcalculator(
            inputs="precip_abs1,precip_abs2",
            output="precip_exit_codes",
            type="raster",
            expression="precip_abs1 + precip_abs2",
            base="exit_codes",
            method=["equal"],
            nprocs=nprocs,
        )
    # Later steps fail too, because the fake tools create no maps.
    assert "Error while mapcalc computation" in capfd.readouterr().err
