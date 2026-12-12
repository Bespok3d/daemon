# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The staged package must arm b3-builder's wheel bake, or the printer goes to pypi at enrollment.

b3-builder bakes a package's Python deps only when it finds requirements.txt at the package ROOT
(ADR-0036, presence-driven). The staging script also puts a copy inside files/, which is the list
the venv provisioning reads back on the printer. Losing the root copy disarms the bake silently:
the build stays green and the .b3 ships with no wheels, so the printer tries to reach the network
for them. This runs the real staging script and asserts both copies, so a disarmed bake is caught.
"""

import json
import subprocess
from pathlib import Path

import bespok3d_contract
import bespok3d_patch

REPO_ROOT = Path(__file__).resolve().parent.parent
STAGING_SCRIPT = REPO_ROOT / "scripts" / "stage-package.sh"
SHARED_ENGINE_SOURCE = Path(bespok3d_patch.__file__).resolve().parent
SHARED_CONTRACT_SOURCE = Path(bespok3d_contract.__file__).resolve().parent


def staged_package_dir() -> Path:
    subprocess.run(["sh", str(STAGING_SCRIPT)], cwd=REPO_ROOT, check=True, capture_output=True)
    package_name: str = json.loads((REPO_ROOT / "manifest.json").read_text())["name"]
    return REPO_ROOT / "dist" / "package" / package_name


def test_requirements_is_staged_at_the_package_root_where_the_bake_reads_it() -> None:
    package = staged_package_dir()

    assert (package / "requirements.txt").is_file(), "the wheel bake is disarmed without this copy"


def test_requirements_is_also_staged_inside_files_for_the_printer() -> None:
    package = staged_package_dir()

    assert (package / "files" / "requirements.txt").is_file()


def test_no_wheels_are_staged_by_hand_because_the_bake_owns_that_payload() -> None:
    package = staged_package_dir()

    assert not (package / "files" / "wheels").exists()


def test_the_patch_engine_ships_where_the_daemon_looks_for_it() -> None:
    package = staged_package_dir()
    engine = package / "files" / "lib_bespok3d" / "python" / "bespok3d_patch"

    assert _module_names(engine) == _module_names(SHARED_ENGINE_SOURCE)


def test_the_contract_ships_where_the_daemon_looks_for_it() -> None:
    package = staged_package_dir()
    contract = package / "files" / "lib_bespok3d" / "python" / "bespok3d_contract"

    assert _module_names(contract) == _module_names(SHARED_CONTRACT_SOURCE)


def _module_names(shared_package_dir: Path) -> set[str]:
    """Every module of a shared package: one missing from the staged copy breaks an import on the
    printer."""
    return {module.name for module in shared_package_dir.glob("*.py")}
