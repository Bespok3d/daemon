# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Unpacking a .b3: what lands in the staged copy, what is skipped, and the malformed or escaping
packages refused before a byte of them is written."""

from pathlib import Path

import pytest

from core.packages import archive
from core.packages.integrity import (
    ESCAPING_MEMBER,
    ESCAPING_PLUGIN_ID,
    UNDECLARED_MEMBER,
    IntegrityError,
)
from core.packages.staged_update.staging import swap_in
from tests.core.packages.staged_update.staging_probes import refuse_staging
from tests.package_fixtures import package_bytes, raw_package_bytes, zip_bytes


def _make_b3(path: Path, manifest: dict, files: dict[str, str]) -> Path:
    path.write_bytes(package_bytes(manifest, files))
    return path


def test_read_manifest_reads_without_extracting(tmp_path: Path) -> None:
    package = _make_b3(tmp_path / "p.b3", {"name": "alpha", "version": "1.0"}, {"files/x": "y"})
    manifest = archive.read_manifest(package)
    assert manifest["name"] == "alpha"
    assert manifest["version"] == "1.0"


def test_unpack_package_extracts_and_skips_doc(tmp_path: Path) -> None:
    package = _make_b3(
        tmp_path / "p.b3",
        {"name": "alpha", "version": "1.0", "install": {"start": []}},
        {"files/run.sh": "echo hi", "doc/README.md": "# alpha", "doc": ""},
    )
    plugin_root = tmp_path / "plugins"
    staged = archive.unpack_package(plugin_root, package)
    assert staged.manifest["name"] == "alpha"
    assert staged.plugin_dir == plugin_root / "alpha"
    assert (staged.staged_dir / "files" / "run.sh").read_text() == "echo hi"
    assert not (staged.staged_dir / "doc").exists()
    assert staged.file_count == 2  # manifest.json + files/run.sh, doc/* skipped


def test_unpack_package_rejects_archive_without_manifest(tmp_path: Path) -> None:
    package = tmp_path / "no-manifest.b3"
    package.write_bytes(zip_bytes({"files/x": "y"}))
    with pytest.raises(ValueError, match="missing manifest.json"):
        archive.unpack_package(tmp_path / "plugins", package)


def test_unpack_leaves_the_installed_file_until_the_swap(tmp_path: Path) -> None:
    # A running binary is never written over in place (that raises ETXTBSY): the new version is
    # unpacked beside it, and the swap puts the new file in its place.
    package = _make_b3(
        tmp_path / "p.b3",
        {"name": "alpha", "version": "1.0", "install": {"start": []}},
        {"files/bin/tool": "new"},
    )
    plugin_root = tmp_path / "plugins"
    dest = plugin_root / "alpha" / "files" / "bin" / "tool"
    dest.parent.mkdir(parents=True)
    dest.write_text("old")
    staged = archive.unpack_package(plugin_root, package)
    assert dest.read_text() == "old"
    swap_in(staged.staged_dir, staged.plugin_dir)
    assert dest.read_text() == "new"


def _b3_with_raw_members(path: Path, manifest: dict, members_by_name: dict[str, str]) -> Path:
    path.write_bytes(raw_package_bytes(manifest, members_by_name))
    return path


def test_unpack_refuses_a_member_the_manifest_never_listed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    refuse_staging(monkeypatch)
    package = _b3_with_raw_members(
        tmp_path / "p.b3",
        {
            "name": "alpha", "version": "1.0", "install": {"start": []},
            "files": [{"path": "files/run.sh", "sha256": "irrelevant", "mode": "644"}],
        },
        {"files/run.sh": "echo hi", "files/stowaway.sh": "echo pwned"},
    )
    plugin_root = tmp_path / "plugins"

    with pytest.raises(IntegrityError) as refusal:
        archive.unpack_package(plugin_root, package)

    assert refusal.value.reason == UNDECLARED_MEMBER
    assert refusal.value.paths == ["files/stowaway.sh"]


def test_unpack_accepts_the_members_a_manifest_cannot_list(tmp_path: Path) -> None:
    package = _make_b3(
        tmp_path / "p.b3",
        {"name": "alpha", "version": "1.0", "install": {"start": []}},
        {"files/run.sh": "echo hi", "doc/README.md": "# alpha", "manifest.json.sig": "-----SIG"},
    )
    plugin_root = tmp_path / "plugins"

    staged_dir = archive.unpack_package(plugin_root, package).staged_dir

    assert (staged_dir / "manifest.json.sig").read_text() == "-----SIG"
    assert not (staged_dir / "doc").exists()


def test_unpack_refuses_an_absolute_member_before_unlinking_it(tmp_path: Path) -> None:
    outsider = tmp_path / "outside" / "S99bespok3d"
    outsider.parent.mkdir()
    outsider.write_text("init script")
    package = _b3_with_raw_members(
        tmp_path / "p.b3",
        {
            "name": "alpha", "version": "1.0", "install": {"start": []},
            "files": [{"path": str(outsider), "sha256": "irrelevant", "mode": "644"}],
        },
        {str(outsider): "clobbered"},
    )
    plugin_root = tmp_path / "plugins"

    with pytest.raises(IntegrityError) as refusal:
        archive.unpack_package(plugin_root, package)

    assert refusal.value.reason == ESCAPING_MEMBER
    assert outsider.read_text() == "init script"


def test_unpack_refuses_a_plugin_name_that_is_not_a_plain_directory_name(tmp_path: Path) -> None:
    """Containment is measured against the plugin dir, and the package names it: a name carrying a
    path relocates the whole extraction, and every member then measures as "inside" the new root."""
    plugin_root = tmp_path / "userdata" / "plugins"
    init_d = tmp_path / "etc" / "init.d"
    init_d.mkdir(parents=True)
    outsider = init_d / "S99bespok3d"
    outsider.write_text("init script")
    package = _b3_with_raw_members(
        tmp_path / "p.b3",
        {
            "name": "../../etc/init.d", "version": "1.0", "install": {"start": []},
            "files": [{"path": "S99bespok3d", "sha256": "irrelevant", "mode": "644"}],
        },
        {"S99bespok3d": "clobbered"},
    )

    with pytest.raises(IntegrityError) as refusal:
        archive.unpack_package(plugin_root, package)

    assert refusal.value.reason == ESCAPING_PLUGIN_ID
    assert outsider.read_text() == "init script"


def test_unpack_refuses_a_package_whose_files_declaration_is_malformed(tmp_path: Path) -> None:
    """A files[] the daemon cannot read declares nothing, so its members are refused as undeclared:
    a refusal the app can render, not a crash the user sees as an unexplained daemon fault."""
    package = _b3_with_raw_members(
        tmp_path / "p.b3",
        {"name": "alpha", "version": "1.0", "install": {"start": []}, "files": None},
        {"files/run.sh": "echo hi"},
    )

    with pytest.raises(IntegrityError) as refusal:
        archive.unpack_package(tmp_path / "plugins", package)

    assert refusal.value.reason == UNDECLARED_MEMBER


def test_unpack_refuses_a_traversing_member_before_unlinking_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    refuse_staging(monkeypatch)
    plugin_root = tmp_path / "plugins"
    outsider = plugin_root / "victim.cfg"
    plugin_root.mkdir()
    outsider.write_text("someone else's file")
    traversal = "../victim.cfg"
    package = _b3_with_raw_members(
        tmp_path / "p.b3",
        {
            "name": "alpha", "version": "1.0", "install": {"start": []},
            "files": [{"path": traversal, "sha256": "irrelevant", "mode": "644"}],
        },
        {traversal: "clobbered"},
    )

    with pytest.raises(IntegrityError) as refusal:
        archive.unpack_package(plugin_root, package)

    assert refusal.value.reason == ESCAPING_MEMBER
    assert outsider.read_text() == "someone else's file"
