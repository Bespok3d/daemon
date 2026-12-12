# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Listed files a package may leave out even on a first install, because the printer never takes
them from the zip: a template's render target, which install writes itself, and the docs, which are
never deployed."""

from pathlib import Path

from core.packages import archive
from tests.core.packages.fake_partial_package import CHANGED, KEPT, KEPT_BYTES, manifest
from tests.package_fixtures import file_entry, raw_package_bytes


def test_a_left_out_render_target_does_not_refuse_the_package(tmp_path: Path) -> None:
    """Install renders that file from the template after unpacking, so the zip need not carry it."""
    template, rendered = "files/settings.cfg.tmpl", "files/rendered.cfg"
    rendering_manifest = {**manifest("1.0"), "files": [file_entry(template, b"port = {port}\n"),
                                                       file_entry(rendered, b"port = 7912\n")]}
    rendering_manifest["install"] = {**rendering_manifest["install"],
                                     "templates": [{"from": template, "to": rendered}]}
    package_path = tmp_path / "rendered.b3"
    package_path.write_bytes(raw_package_bytes(rendering_manifest, {template: "port = {port}\n"}))

    staged_dir = archive.unpack_package(tmp_path / "plugins", package_path).staged_dir

    assert (staged_dir / template).is_file()
    assert not (staged_dir / rendered).exists()


def test_left_out_docs_do_not_refuse_a_first_install(tmp_path: Path) -> None:
    """Docs ship inside the package but are never deployed, so nothing on disk could vouch."""
    documented_manifest = manifest("1.0")
    readme_entry = file_entry("doc/README.md", b"docs")
    documented_manifest["files"] = [*documented_manifest["files"], readme_entry]
    package_path = tmp_path / "documented.b3"
    shipped = {KEPT: KEPT_BYTES, CHANGED: b"v1.0\n"}
    package_path.write_bytes(raw_package_bytes(documented_manifest, shipped))

    staged_dir = archive.unpack_package(tmp_path / "plugins", package_path).staged_dir

    assert (staged_dir / KEPT).read_bytes() == KEPT_BYTES
