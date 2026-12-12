#!/usr/bin/env bash
# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
set -euo pipefail

# The daemon's self-contained gate: ruff + mypy + pytest on Python 3.11 (the device runtime). It
# resolves the repo root from its own path and runs every check with cwd=repo so the daemon's
# pyproject.toml (ruff rules + strict mypy + pytest config) is discovered and applied. Running mypy
# from a directory without that config silently downgrades it to lenient defaults, which is exactly how
# 19 genuine type errors stayed hidden while the daemon lived inside the monorepo gate.
#
# Python 3.11 is REQUIRED: the printer runs it, a newer local interpreter hides target-vs-test
# mismatches, and mypy still checks 3.11 syntax. Prefer a real python3.11; else provision a
# PROJECT-LOCAL one via uv (a standalone build in uv's cache, never a system install); else exit
# loudly. Never silently fall back to another interpreter.

export PYTHONDONTWRITEBYTECODE=1

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV="$REPO_DIR/.venv"

# The detectors that enforce a workspace-wide rule live in one place and are invoked by every repo's
# gate: the npm package @bespok3d/tooling, an exact-pinned devDependency in package.json. This is the
# only line that knows where they are. `|| true` because a missing or stale install must reach the
# message below instead of ending the script silently under `set -e`. The contract test reads its
# sample from the npm package @bespok3d/contract, so a missing sample gets the same message.
B3D_TOOLING="${B3D_TOOLING:-$(cd "$REPO_DIR" && npx --no-install b3d-tooling-path || true)}"
CONTRACT_SAMPLE="$REPO_DIR/node_modules/@bespok3d/contract/fixtures/daemon-contract.json"
if [ ! -f "$B3D_TOOLING/gate-lib.sh" ] || [ ! -f "$B3D_TOOLING/python-tools.txt" ] \
    || [ ! -f "$CONTRACT_SAMPLE" ]; then
    echo "The shared gate helpers (@bespok3d/tooling) or the contract sample (@bespok3d/contract) are" >&2
    echo "missing or out of date. Run this once from the repo root, then try again:" >&2
    echo "  npm ci" >&2
    echo "See CONTRIBUTING.md for the full environment setup." >&2
    exit 1
fi

# The reporting shell (run_check, gate_summary) and the Python 3.11 lookup every repo's gate shares.
# shellcheck source=/dev/null
. "$B3D_TOOLING/gate-lib.sh"

cd "$REPO_DIR"

# The interpreter comes from the shared helper, which resolves python3.11 to its real file: a venv built
# from a symlinked python3.11 (as uv installs it) cannot find its standard library and fails to set up.
PYTHON_BIN="$(b3d_python311_bin || true)"
if [ -z "$PYTHON_BIN" ] || ! "$PYTHON_BIN" --version 2>&1 | grep -q "^Python 3\.11\."; then
    echo "ERROR: Python 3.11 (the daemon's target runtime) is required but was not found and could" >&2
    echo "       not be provisioned. Install python3.11 or uv; refusing to run on another interpreter." >&2
    exit 2
fi

if [ -d "$VENV" ] && ! "$VENV/bin/python" --version 2>&1 | grep -q "^Python 3\.11\."; then
    echo "Daemon .venv is $("$VENV/bin/python" --version 2>&1), not 3.11; rebuilding..."
    rm -rf "$VENV"
fi
# The .venv must follow a changed pin too (bespok3d-contract is staged from it), so it is rebuilt
# whenever a requirements list differs from the lists it was built from. Rebuilt, not reinstalled
# over: pip never removes a package dropped from a list, and CI always starts from a fresh .venv.
# Compared by content, not file time: the shared tool list comes from an npm package, whose files all
# carry the same fixed date, so a newer-than test would miss a bump of it.
REQUIREMENT_LISTS=(requirements.txt requirements-dev.txt "$B3D_TOOLING_DIR/python-tools.txt")
INSTALLED_LISTS="$VENV/.requirements-installed"
if [ -d "$VENV" ] && ! cat "${REQUIREMENT_LISTS[@]}" | cmp -s - "$INSTALLED_LISTS"; then
    echo "The requirements changed since the daemon .venv was built; rebuilding..."
    rm -rf "$VENV"
fi
if [ ! -d "$VENV" ]; then
    echo "Creating .venv ($("$PYTHON_BIN" --version 2>&1))..."
    "$PYTHON_BIN" -m venv "$VENV"
    "$VENV/bin/pip" install --quiet -r requirements.txt -r requirements-dev.txt \
        -r "$B3D_TOOLING_DIR/python-tools.txt"
    cat "${REQUIREMENT_LISTS[@]}" > "$INSTALLED_LISTS"
fi

echo "Daemon gate (Python $("$VENV/bin/python" --version 2>&1 | awk '{print $2}'))"
em_dash_check "$REPO_DIR" --name S99bespok3d --name s10bespok3d-daemon
workflow_pinning_check "$REPO_DIR"
release_trigger_check "$REPO_DIR"
run_check "cross-file private imports" "$VENV/bin/python" scripts/private_import_guard.py
run_check "generic-daemon boundary" "$VENV/bin/python" scripts/generic_daemon_guard.py
run_check "size ratchet" "$VENV/bin/python" scripts/size_ratchet.py
run_check "pytest" "$VENV/bin/pytest" --tb=short -q
run_check "ruff"   "$VENV/bin/ruff" check .
run_check "mypy"   "$VENV/bin/mypy" .

gate_summary
