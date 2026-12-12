# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Running one function of the daemon's startup script, the way the printer's shell does.

The script is sourced, so one function runs with nothing else of the script around it, under a bare
PATH so no tool from the test machine's own setup is picked up. Arguments reach the shell as $1,
$2, never spliced into the command, so a path with spaces or quotes cannot change what runs.
"""
import shlex
import subprocess
from pathlib import Path

INIT_SCRIPT = Path(__file__).resolve().parents[1] / "s10bespok3d-daemon"
INIT_PATH = "/usr/bin:/bin"


def run_script_function(
    shell_lines: str, *arguments: str, environment: dict[str, str] | None = None,
) -> None:
    command = f". {shlex.quote(str(INIT_SCRIPT))}; {shell_lines}"
    subprocess.run(
        ["sh", "-c", command, "init-script", *arguments],
        env={**(environment or {}), "PATH": INIT_PATH},
        check=True,
    )
