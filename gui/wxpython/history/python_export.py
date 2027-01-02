"""
@package history.python_export

@brief Convert GRASS history commands into Python code and scripts

SPDX-FileCopyrightText: 2026 GRASS Development Team
SPDX-License-Identifier: GPL-2.0-or-later
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import grass.script as gs
from grass.grassdb import history
from grass.script import task as gtask

if TYPE_CHECKING:
    from collections.abc import Sequence
    import os

API_FLAVORS = {0: "tools", 1: "script", 2: "pygrass"}


def get_api_flavor(selection: int) -> str:
    """Map the ``cmd.pythonAPI`` setting index to an API flavor name."""
    return API_FLAVORS.get(selection, "tools")


def command_to_python(
    command: str, api_flavor: str = "tools", tools_var: str | None = None
) -> str:
    """Convert a GRASS command string into a single Python call.

    :param command: command string as stored in history
    :param api_flavor: one of ``"tools"``, ``"script"``, or ``"pygrass"``
    :param tools_var: optional ``Tools`` instance variable name for script output
    :return: formatted Python call, or an empty string if *command* is blank
    """
    cmd = gs.split(command)
    if not cmd:
        return ""

    module_name = cmd[0]
    args_str = gtask.cmd_to_python_args(cmd)

    if api_flavor == "tools":
        target = tools_var or "Tools()"
        method_name = module_name.replace(".", "_")
        return f"{target}.{method_name}({args_str})"
    if api_flavor == "script":
        if args_str:
            return f'gs.run_command("{module_name}", {args_str})'
        return f'gs.run_command("{module_name}")'
    if args_str:
        return f'Module("{module_name}", {args_str})'
    return f'Module("{module_name}")'


def commands_to_python_script(
    commands: Sequence[str], api_flavor: str = "tools"
) -> str:
    """Convert a sequence of GRASS commands into a runnable Python script.

    :param commands: sequence of GRASS command strings
    :param api_flavor: one of ``"tools"``, ``"script"``, or ``"pygrass"``
    :return: Python script source code ending with a newline
    """
    lines: list[str] = []
    tools_var: str | None = None

    if api_flavor == "tools":
        lines.append("from grass.tools import Tools")
        tools_var = "tools"
    elif api_flavor == "script":
        lines.append("import grass.script as gs")
    else:
        lines.append("from grass.pygrass.modules import Module")

    calls = [
        call
        for cmd in commands
        if cmd.strip()
        for call in [command_to_python(cmd, api_flavor=api_flavor, tools_var=tools_var)]
        if call
    ]

    if calls:
        lines.append("")
        if api_flavor == "tools":
            lines.append("tools = Tools()")
            lines.append("")
        lines.extend(calls)

    return "\n".join(lines) + "\n"


def export_history_as_python(
    history_path: str | os.PathLike[str],
    target_path: str | os.PathLike[str],
    api_flavor: str = "tools",
) -> None:
    """Read a GRASS history log and write it out as a Python script.

    :param history_path: path to the source history file (``.json`` or ``.txt``)
    :param target_path: destination ``.py`` file path
    :param api_flavor: one of ``"tools"``, ``"script"``, or ``"pygrass"``
    """
    entries = history.read(history_path)
    commands = [entry["command"] for entry in entries if entry.get("command")]
    script = commands_to_python_script(commands, api_flavor=api_flavor)
    Path(target_path).write_text(script, encoding="utf-8")
