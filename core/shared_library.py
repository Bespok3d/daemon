# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The road to the shared Bespok3d Python packages (the bespok3d-contract distribution).

A development venv installs them from requirements.txt. On the printer the package staging vendors
them at `lib_bespok3d/python` beside the daemon's own modules, so the path is derived from this file
and never from an environment variable: an already-enrolled printer keeps a launcher script written
before this existed, and appending here means the daemon finds the packages without the printer
being re-enrolled. Appended, not prepended, so an installed distribution wins over the vendored
copy."""
import sys
from pathlib import Path

SHARED_PYTHON_DIR = Path(__file__).resolve().parents[1] / "lib_bespok3d" / "python"


def ensure_shared_packages_importable() -> None:
    entry = str(SHARED_PYTHON_DIR)
    if entry not in sys.path:
        sys.path.append(entry)
