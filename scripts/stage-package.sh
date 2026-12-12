#!/bin/sh
# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
# Lay the daemon out as a plugin source dir so b3-builder can pack, stamp and SIGN it exactly like
# every other plugin ("b3 zero", ADR-0030). The daemon keeps its natural Python layout at the repo
# root (version.py, daemon.py, api/, core/, protocol/, the autostart scripts, and the patch engine from
# the bespok3d-contract distribution), which is not the shape a packer reads, so this stages the
# DEPLOYABLE subset into the shape every plugin repo already stores on disk:
# dist/package/bespok3d-daemon/{manifest.json, files/, doc/}.
#
# The only thing that stays different from a normal plugin is WHO installs it: the adapter puts this
# package on the printer at enrollment, the daemon never installs itself.
#
# The adapter deploys whatever this package holds, so no other file has to mirror what is staged
# here. EXCLUDES tests/, tests_invitro/, scripts/, .github/, the contributor docs, pyproject.toml,
# requirements-dev.txt, and every cache. requirements.txt is staged TWICE because two readers need
# it in two places: at the package ROOT it is the ADR-0036 declaration that arms b3-builder's wheel
# bake, which is what puts the daemon's Python deps in the payload so the printer never reaches
# pypi; inside files/ it is the list the venv provisioning reads back off the installed tree on the
# printer.
#
# Requires: jq, and the gate's .venv (scripts/check.sh builds it from requirements.txt).
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_DIR="$(dirname "$SCRIPT_DIR")"
MANIFEST="$REPO_DIR/manifest.json"

command -v jq >/dev/null 2>&1 || { echo "ERROR: 'jq' is required." >&2; exit 1; }

name=$(jq -r '.name' "$MANIFEST")
stage_dir="$REPO_DIR/dist/package/$name"
files_root="$stage_dir/files"

rm -rf "$stage_dir"
mkdir -p "$files_root" "$stage_dir/doc"
cp -p "$MANIFEST" "$stage_dir/manifest.json"

for top_file in version.py daemon.py S99bespok3d s10bespok3d-daemon requirements.txt; do
  cp -p "$REPO_DIR/$top_file" "$files_root/$top_file"
done

cp -p "$REPO_DIR/requirements.txt" "$stage_dir/requirements.txt"

# The jinni runtime is a SEPARATE app (klipper-jinni); the daemon ships only its own halves plus the
# shared `protocol` package the jinni imports. The adapter deploys the jinni runtime alongside.
for tree in api core protocol; do
  ( cd "$REPO_DIR" && find "$tree" -type f -name '*.py' ! -path '*/__pycache__/*' ) \
    | while read -r rel; do
        mkdir -p "$files_root/$(dirname "$rel")"
        cp -p "$REPO_DIR/$rel" "$files_root/$rel"
      done
done

# The shared packages (the patch engine, the contract) come from the pinned bespok3d-contract
# distribution installed in the gate's .venv. They ship at lib_bespok3d/python beside the daemon's own
# modules: the on-printer path that core/shared_library.py puts on sys.path, unchanged so
# already-enrolled printers keep importing them.
venv_python="$REPO_DIR/.venv/bin/python"
[ -x "$venv_python" ] || { echo "ERROR: no .venv; run scripts/check.sh first." >&2; exit 1; }
for shared_package in bespok3d_patch bespok3d_contract; do
  package_source=$("$venv_python" -I -c "import importlib, pathlib; print(pathlib.Path(importlib.import_module('$shared_package').__file__).parent)")
  package_target="$files_root/lib_bespok3d/python/$shared_package"
  ( cd "$package_source" && find . -type f -name '*.py' ! -path '*/__pycache__/*' ) \
    | while read -r rel; do
        mkdir -p "$package_target/$(dirname "$rel")"
        cp -p "$package_source/$rel" "$package_target/$rel"
      done
done

# Ship only the user-facing docs to the printer; the contributor docs (architecture, engineering-rules)
# stay in doc/ and are not staged.
for shipped_doc in README.md CHANGELOG.md; do
  cp -p "$REPO_DIR/doc/$shipped_doc" "$stage_dir/doc/$shipped_doc"
done

echo "Staged: $stage_dir"
