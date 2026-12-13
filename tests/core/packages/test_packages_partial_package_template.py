# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""An update whose package leaves out a template the printer already holds still renders it.

Root renders a template only from the plugin's own single-link file. The carried template is copied
for that reason, never linked: a link would give it a second name and every such update would fail.
"""

import json
import os
from pathlib import Path

import pytest

from core.packages import archive
from core.packages.carry import carry_installed_state
from core.packages.integrity import MISSING_MEMBER, IntegrityError
from core.packages.staged_update.staging import swap_in
from core.packages.template_copies import copy_carried_templates
from core.packages.templates import render_templates
from tests.package_fixtures import file_entry, raw_package_bytes

PLUGIN = "rfid-bambu"
TEMPLATE_SOURCE = "files/klipper/rfid.cfg.tmpl"
TEMPLATE_OUTPUT = "files/klipper/rfid.cfg"
TEMPLATE_BYTES = b"[rfid]\nport: $PORT\n"
CHANGED = "files/reader.py"
TEMPLATES = [{"from": TEMPLATE_SOURCE, "to": TEMPLATE_OUTPUT}]


def _manifest(version: str) -> dict:
    return {
        "name": PLUGIN, "version": version,
        "install": {"dirs": [], "symlinks": [], "patches": [], "start": [], "templates": TEMPLATES},
        "files": [file_entry(TEMPLATE_SOURCE, TEMPLATE_BYTES),
                  file_entry(CHANGED, f"v{version}\n".encode())],
    }


def _installed(plugin_root: Path) -> Path:
    plugin_dir = plugin_root / PLUGIN
    (plugin_dir / "files" / "klipper").mkdir(parents=True)
    (plugin_dir / "manifest.json").write_text(json.dumps(_manifest("1.0")))
    (plugin_dir / TEMPLATE_SOURCE).write_bytes(TEMPLATE_BYTES)
    (plugin_dir / CHANGED).write_text("v1.0\n")
    return plugin_dir


def _package_without_the_template(tmp_path: Path) -> Path:
    package_path = tmp_path / f"{PLUGIN}-2.0.b3"
    package_path.write_bytes(raw_package_bytes(_manifest("2.0"), {CHANGED: "v2.0\n"}))
    return package_path


def test_a_left_out_template_is_rendered_after_the_update(tmp_path: Path) -> None:
    plugin_dir = _installed(tmp_path)

    staged = archive.unpack_package(tmp_path, _package_without_the_template(tmp_path))
    swap_in(staged.staged_dir, staged.plugin_dir)
    templates_phase = render_templates(TEMPLATES, plugin_dir, {"PORT": "7912"})

    assert templates_phase["ok"], templates_phase
    assert (plugin_dir / TEMPLATE_OUTPUT).read_text() == "[rfid]\nport: 7912\n"


def test_the_left_out_template_is_a_copy_not_a_second_name(tmp_path: Path) -> None:
    plugin_dir = _installed(tmp_path)

    staged = archive.unpack_package(tmp_path, _package_without_the_template(tmp_path))

    staged_template = os.stat(staged.staged_dir / TEMPLATE_SOURCE)
    assert staged_template.st_nlink == 1
    assert (staged.staged_dir / TEMPLATE_SOURCE).read_bytes() == TEMPLATE_BYTES
    assert os.stat(plugin_dir / TEMPLATE_SOURCE).st_nlink == 1


def test_a_left_out_template_with_a_second_name_refuses_the_update(tmp_path: Path) -> None:
    plugin_dir = _installed(tmp_path)
    os.link(plugin_dir / TEMPLATE_SOURCE, tmp_path / "users-second-name")

    with pytest.raises(IntegrityError) as refusal:
        archive.unpack_package(tmp_path, _package_without_the_template(tmp_path))

    assert (refusal.value.reason, refusal.value.paths) == (MISSING_MEMBER, [TEMPLATE_SOURCE])



def test_the_carry_just_before_the_swap_keeps_the_copied_template(tmp_path: Path) -> None:
    plugin_dir = _installed(tmp_path)
    staged = archive.unpack_package(tmp_path, _package_without_the_template(tmp_path))
    copied = os.stat(staged.staged_dir / TEMPLATE_SOURCE)

    carry_installed_state(plugin_dir, staged.staged_dir, set(staged.shipped),
                          frozenset({TEMPLATE_SOURCE}))

    assert os.stat(staged.staged_dir / TEMPLATE_SOURCE).st_ino == copied.st_ino
    assert os.stat(plugin_dir / TEMPLATE_SOURCE).st_nlink == 1


def test_a_template_copy_never_writes_through_a_folder_link(tmp_path: Path) -> None:
    plugin_dir = _installed(tmp_path)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    staged_dir = tmp_path / "staged"
    (staged_dir / "files").mkdir(parents=True)
    (staged_dir / "files" / "klipper").symlink_to(elsewhere)

    with pytest.raises(OSError):
        copy_carried_templates(plugin_dir, staged_dir, frozenset({TEMPLATE_SOURCE}))

    assert list(elsewhere.iterdir()) == []
