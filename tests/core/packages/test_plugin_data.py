# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Erasing and backing up one plugin's own data (core/packages/plugin_data.py and the uninstall
option that uses it). The user asks to erase a plugin's data when removing it: only the data folders
that plugin declares go, never one another installed plugin also declares, never what a folder
replaced by a link points at, and never the data of the dependents a cascade removes with it.
Without the option, the data stays for a reinstall. The backup packs the same folders.

Before, uninstall had no way to erase a plugin's data, and no call packed it for a backup.

The fixture printer is fake throughout: made-up plugin ids, folders under tmp_path.
"""

import io
import json
import os
import tarfile
from pathlib import Path

import pytest

from core.packages import plugin_data, uninstaller

SECRET_FILE = "account.secrets"
SECRET_TEXT = "the account link\n"


def _install(plugin_root: Path, plugin_id: str, data: list[str], depends: tuple[str, ...] = ()) -> None:  # noqa: E501
    _write_manifest(plugin_root, plugin_id, {"data": data}, depends)


def _write_manifest(plugin_root: Path, plugin_id: str, install: dict, depends: tuple[str, ...] = ()) -> None:  # noqa: E501
    plugin_dir = plugin_root / plugin_id
    plugin_dir.mkdir(parents=True)
    manifest = {"name": plugin_id, "install": install, "provides": [plugin_id],
                "depends": list(depends)}
    (plugin_dir / "manifest.json").write_text(json.dumps(manifest))


def _erase_fails(data_folders: list[Path]) -> None:
    raise OSError("the data folder could not be erased")


def _unpacked(archive_bytes: bytes | None) -> tarfile.TarFile:
    assert archive_bytes is not None
    return tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:gz")


def _data_folder(bespok3d: Path, name: str) -> Path:
    folder = bespok3d / "var" / "lib" / name
    folder.mkdir(parents=True)
    (folder / SECRET_FILE).write_text(SECRET_TEXT)
    return folder


@pytest.fixture
def bespok3d(tmp_path: Path) -> Path:
    return tmp_path / "bespok3d"


@pytest.fixture
def plugin_root(bespok3d: Path) -> Path:
    return bespok3d / "usr" / "local" / "plugins"


@pytest.fixture
def printer_vars(bespok3d: Path) -> dict[str, str]:
    return {"BESPOK3D": str(bespok3d)}


def test_erasing_removes_the_plugins_own_data_folders(
    plugin_root: Path, bespok3d: Path, printer_vars: dict[str, str],
) -> None:
    _install(plugin_root, "fake-remote", ["fake-remote"])
    own_folder = _data_folder(bespok3d, "fake-remote")

    uninstaller.run_uninstall(plugin_root, "fake-remote", printer_vars, erase_data=True)

    assert not own_folder.exists()


def test_without_erasing_the_data_stays_for_a_reinstall(
    plugin_root: Path, bespok3d: Path, printer_vars: dict[str, str],
) -> None:
    _install(plugin_root, "fake-remote", ["fake-remote"])
    own_folder = _data_folder(bespok3d, "fake-remote")

    uninstaller.run_uninstall(plugin_root, "fake-remote", printer_vars)

    assert (own_folder / SECRET_FILE).read_text() == SECRET_TEXT


def test_a_folder_another_installed_plugin_declares_is_kept(
    plugin_root: Path, bespok3d: Path, printer_vars: dict[str, str],
) -> None:
    _install(plugin_root, "fake-remote", ["fake-remote", "fake-shared"])
    _install(plugin_root, "fake-neighbour", ["fake-shared"])
    own_folder = _data_folder(bespok3d, "fake-remote")
    shared_folder = _data_folder(bespok3d, "fake-shared")

    uninstaller.run_uninstall(plugin_root, "fake-remote", printer_vars, erase_data=True)

    assert not own_folder.exists()
    assert (shared_folder / SECRET_FILE).read_text() == SECRET_TEXT


def test_a_dependent_removed_with_the_plugin_keeps_its_data(
    plugin_root: Path, bespok3d: Path, printer_vars: dict[str, str],
) -> None:
    _install(plugin_root, "fake-remote", ["fake-remote"])
    _install(plugin_root, "fake-addon", ["fake-addon"], depends=("fake-remote",))
    _data_folder(bespok3d, "fake-remote")
    dependent_folder = _data_folder(bespok3d, "fake-addon")

    removed = uninstaller.run_uninstall(plugin_root, "fake-remote", printer_vars, cascade=True,
                                        erase_data=True)

    assert removed == ["fake-addon", "fake-remote"]
    assert (dependent_folder / SECRET_FILE).read_text() == SECRET_TEXT


def test_a_data_folder_replaced_by_a_link_loses_only_the_link(
    plugin_root: Path, bespok3d: Path, tmp_path: Path, printer_vars: dict[str, str],
) -> None:
    _install(plugin_root, "fake-remote", ["fake-remote"])
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / SECRET_FILE).write_text(SECRET_TEXT)
    linked_folder = bespok3d / "var" / "lib" / "fake-remote"
    linked_folder.parent.mkdir(parents=True)
    linked_folder.symlink_to(elsewhere)

    uninstaller.run_uninstall(plugin_root, "fake-remote", printer_vars, erase_data=True)

    assert not linked_folder.is_symlink()
    assert (elsewhere / SECRET_FILE).read_text() == SECRET_TEXT


def test_a_name_outside_the_data_folder_is_refused_before_anything_is_removed(
    plugin_root: Path, printer_vars: dict[str, str],
) -> None:
    _install(plugin_root, "fake-remote", ["../etc"])

    with pytest.raises(ValueError):
        uninstaller.run_uninstall(plugin_root, "fake-remote", printer_vars, erase_data=True)

    assert (plugin_root / "fake-remote" / "manifest.json").exists()


def test_a_plugin_that_is_not_installed_is_named_as_such(
    plugin_root: Path, printer_vars: dict[str, str],
) -> None:
    plugin_root.mkdir(parents=True)

    with pytest.raises(FileNotFoundError):
        plugin_data.own_data_folders(plugin_root, "fake-ghost", printer_vars)


def test_a_folder_another_plugin_creates_through_its_legacy_dirs_is_kept(
    plugin_root: Path, bespok3d: Path, printer_vars: dict[str, str],
) -> None:
    _install(plugin_root, "fake-remote", ["fake-remote", "fake-shared"])
    _write_manifest(plugin_root, "fake-legacy", {"dirs": ["$BESPOK3D/var/lib/fake-shared/cache"]})
    shared_folder = _data_folder(bespok3d, "fake-shared")

    uninstaller.run_uninstall(plugin_root, "fake-remote", printer_vars, erase_data=True)

    assert (shared_folder / SECRET_FILE).read_text() == SECRET_TEXT


def test_a_neighbour_whose_manifest_cannot_be_read_stops_the_erase_before_anything_is_removed(
    plugin_root: Path, bespok3d: Path, printer_vars: dict[str, str],
) -> None:
    _install(plugin_root, "fake-remote", ["fake-remote"])
    _install(plugin_root, "fake-torn", [])
    (plugin_root / "fake-torn" / "manifest.json").write_text("{torn")
    own_folder = _data_folder(bespok3d, "fake-remote")

    with pytest.raises(ValueError, match="fake-torn"):
        uninstaller.run_uninstall(plugin_root, "fake-remote", printer_vars, erase_data=True)

    assert (plugin_root / "fake-remote" / "manifest.json").exists()
    assert (own_folder / SECRET_FILE).read_text() == SECRET_TEXT


def test_a_plugin_whose_own_manifest_cannot_be_read_is_refused_before_anything_is_removed(
    plugin_root: Path, bespok3d: Path, printer_vars: dict[str, str],
) -> None:
    _install(plugin_root, "fake-remote", ["fake-remote"])
    (plugin_root / "fake-remote" / "manifest.json").write_text("{torn")

    with pytest.raises(ValueError, match="fake-remote"):
        uninstaller.run_uninstall(plugin_root, "fake-remote", printer_vars, erase_data=True)

    assert (plugin_root / "fake-remote").exists()


def test_a_failed_erase_still_restarts_the_services_the_removal_needs(
    monkeypatch: pytest.MonkeyPatch, plugin_root: Path, bespok3d: Path,
    printer_vars: dict[str, str],
) -> None:
    _install(plugin_root, "fake-remote", ["fake-remote"])
    _data_folder(bespok3d, "fake-remote")
    restarted: list[list[str]] = []
    monkeypatch.setattr(uninstaller, "removal_restart_commands", lambda *sent: ["fake restart"])
    monkeypatch.setattr(uninstaller, "restart_services",
                        lambda root, commands, *rest: restarted.append(commands))
    monkeypatch.setattr(uninstaller, "erase_data_folders", _erase_fails)

    with pytest.raises(OSError):
        uninstaller.run_uninstall(plugin_root, "fake-remote", printer_vars, erase_data=True)

    assert restarted == [["fake restart"]]


def test_the_backup_holds_the_folders_under_their_own_names(
    plugin_root: Path, bespok3d: Path, printer_vars: dict[str, str],
) -> None:
    _install(plugin_root, "fake-remote", ["fake-remote", "fake-cache"])
    _data_folder(bespok3d, "fake-remote")
    data_folders = plugin_data.own_data_folders(plugin_root, "fake-remote", printer_vars)

    archive_bytes = plugin_data.pack_data_folders(data_folders)

    with _unpacked(archive_bytes) as archive:
        packed_secret = archive.extractfile(f"fake-remote/{SECRET_FILE}")
        assert packed_secret is not None
        assert packed_secret.read().decode() == SECRET_TEXT
        assert not any(member.startswith("fake-cache") for member in archive.getnames())


def test_the_backup_packs_a_link_inside_as_a_link_never_what_it_points_at(
    bespok3d: Path, tmp_path: Path,
) -> None:
    own_folder = _data_folder(bespok3d, "fake-remote")
    outside_secret = tmp_path / "outside.secrets"
    outside_secret.write_text("not this plugin's\n")
    (own_folder / "pointer").symlink_to(outside_secret)

    archive_bytes = plugin_data.pack_data_folders([own_folder])

    with _unpacked(archive_bytes) as archive:
        assert archive.getmember("fake-remote/pointer").issym()


def test_the_backup_leaves_out_a_file_linked_in_under_a_second_name(
    bespok3d: Path, tmp_path: Path,
) -> None:
    own_folder = _data_folder(bespok3d, "fake-remote")
    outside_secret = tmp_path / "outside.secrets"
    outside_secret.write_text("not this plugin's\n")
    os.link(outside_secret, own_folder / "linked")

    archive_bytes = plugin_data.pack_data_folders([own_folder])

    with _unpacked(archive_bytes) as archive:
        assert "fake-remote/linked" not in archive.getnames()
        assert f"fake-remote/{SECRET_FILE}" in archive.getnames()


def test_data_too_large_to_hold_in_memory_is_refused(
    monkeypatch: pytest.MonkeyPatch, bespok3d: Path,
) -> None:
    own_folder = _data_folder(bespok3d, "fake-remote")
    monkeypatch.setattr(plugin_data, "BACKUP_SIZE_CAP_BYTES", len(SECRET_TEXT) - 1)

    with pytest.raises(ValueError):
        plugin_data.pack_data_folders([own_folder])


def test_there_is_no_backup_when_the_plugin_has_no_data_there(bespok3d: Path) -> None:
    assert plugin_data.pack_data_folders([bespok3d / "var" / "lib" / "fake-remote"]) is None
