# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""After every path that writes a plugin, its data folders belong to the runtime user and its
startup script belongs to root, with no folder on the way to it the runtime user can write. So do
the daemon's own records. A plugin root runs a service from stays root's whole, data folders
included.

Before, the whole plugin folder was given to the runtime user, startup script included, so a
service running as that user could change the script root runs at boot; and the data folders under
`$BESPOK3D/var/lib` stayed root's, so the same service could not write its own data. A root service
ran files the runtime user owned, so that user could run code as root. The runtime user owned the
stored manifest, whose start commands root runs again on reconfigure and recovery.
"""

import io
import os
import stat
import zipfile
from collections.abc import Callable
from pathlib import Path

import pytest

from core import packages
from core.packages import data_folders, ownership, reconfigurer
from core.packages.daemon_records import RECORD_FILES
from core.packages.manifest import readable_manifest
from core.packages.ownership import fix_ownership
from core.packages.ownership_mend import mend_installed_ownership
from core.packages.recovery.reapply import ServiceLedger, recover_one
from core.packages.restore import restore_files
from tests.core.packages.fake_service_plugin import (
    BOOT_SCRIPT,
    KLIPPER_CLASS,
    PLUGIN_ID,
    Printer,
    install_version,
    worker_manifest,
    worker_package,
)

RUNTIME_WRITABLE = 0o022
NEW_SETTINGS = {"WORKER_PORT": "7913"}
Rewrite = Callable[[Printer, Path, str | None], None]


def _update(printer: Printer, tmp_path: Path, runas: str | None) -> None:
    install_version(printer, tmp_path, worker_manifest("0.2.0", ["a.cfg"], runas=runas))


def _batch_update(printer: Printer, tmp_path: Path, runas: str | None) -> None:
    update = worker_package(tmp_path, worker_manifest("0.2.0", ["a.cfg"], runas=runas))
    results = packages.update_batch(printer.vars, [update], {PLUGIN_ID: NEW_SETTINGS})
    assert all(result["ok"] for result in results)


def _reconfigure(printer: Printer, _tmp_path: Path, _runas: str | None) -> None:
    packages.reconfigure(PLUGIN_ID, printer.vars, NEW_SETTINGS)


def _restore(printer: Printer, _tmp_path: Path, _runas: str | None) -> None:
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as restore_zip:
        restore_zip.writestr("files/worker.py", "run()\n")
    archive.seek(0)
    installed = readable_manifest(printer.plugin_dir)
    assert installed is not None
    restore_files(printer.plugin_dir, installed, archive, printer.vars)


def _recover_after_an_older_daemon(printer: Printer, _tmp_path: Path, _runas: str | None) -> None:
    for left_writable in _boot_script_chain(printer):
        left_writable.chmod(0o777)
    installed = readable_manifest(printer.plugin_dir)
    assert installed is not None
    result, _deferred = recover_one(printer.plugin_dir, installed, ServiceLedger(set(), set()),
                                    printer.vars)
    assert result["ok"]


def _boot_script_chain(printer: Printer) -> list[Path]:
    script = printer.plugin_dir / BOOT_SCRIPT
    return [script, script.parent, script.parent.parent, printer.plugin_dir]


def _assert_root_only(printer: Printer) -> None:
    for on_the_way in _boot_script_chain(printer):
        status = on_the_way.lstat()
        assert (status.st_uid, status.st_mode & RUNTIME_WRITABLE) == (os.geteuid(), 0), on_the_way
        assert status.st_ino in printer.sealed_for_root, on_the_way


def _assert_handed_over_without_the_boot_script(printer: Printer) -> None:
    given = set(printer.given_to_runtime_user)
    assert {"worker.py", "files"} <= given
    assert not given & {"s65worker", "init.d", "etc", str(printer.plugin_dir), *RECORD_FILES}


def _assert_records_root_only(printer: Printer) -> None:
    records = [printer.plugin_dir / record for record in RECORD_FILES]
    present = [record for record in records if record.exists()]
    assert printer.plugin_dir / "manifest.json" in present
    assert all(record.stat().st_ino in printer.sealed_for_root for record in present)


def test_install_gives_the_data_folder_to_the_runtime_user_even_one_left_by_an_older_install(
    printer: Printer, tmp_path: Path,
) -> None:
    printer.data_folder.mkdir(parents=True)

    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"], runas=KLIPPER_CLASS))

    assert str(printer.data_folder) in printer.given_to_runtime_user
    _assert_handed_over_without_the_boot_script(printer)
    _assert_root_only(printer)


EVERY_REWRITE = [_update, _batch_update, _reconfigure, _restore, _recover_after_an_older_daemon]


@pytest.mark.parametrize("rewrite", EVERY_REWRITE)
def test_every_rewrite_keeps_the_startup_script_root_only(
    printer: Printer, tmp_path: Path, rewrite: Rewrite,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"], runas=KLIPPER_CLASS))
    printer.given_to_runtime_user.clear()
    printer.sealed_for_root.clear()

    rewrite(printer, tmp_path, KLIPPER_CLASS)

    _assert_handed_over_without_the_boot_script(printer)
    _assert_root_only(printer)
    _assert_records_root_only(printer)


@pytest.mark.parametrize("rewrite", EVERY_REWRITE)
def test_every_rewrite_takes_a_plugin_with_a_root_service_back_for_root_whole(
    printer: Printer, tmp_path: Path, rewrite: Rewrite,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"]))
    printer.taken_back_for_root.clear()

    rewrite(printer, tmp_path, None)

    assert printer.given_to_runtime_user == []
    taken_back = set(printer.taken_back_for_root)
    assert {str(printer.plugin_dir), str(printer.data_folder), "worker.py", "files"} <= taken_back
    _assert_root_only(printer)


def test_install_never_gives_a_plugin_with_a_root_service_to_the_runtime_user(
    printer: Printer, tmp_path: Path,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"]))

    assert printer.given_to_runtime_user == []
    assert {str(printer.plugin_dir), str(printer.data_folder)} <= set(printer.taken_back_for_root)


def test_a_data_name_that_leaves_the_data_folder_is_never_given_away(
    printer: Printer, tmp_path: Path,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"], runas=KLIPPER_CLASS))
    escaping = worker_manifest("0.1.0", ["a.cfg"], runas=KLIPPER_CLASS)
    escaping["install"]["data"] = ["../../../etc"]
    (tmp_path / "etc").mkdir()
    printer.given_to_runtime_user.clear()

    ownership = fix_ownership(printer.plugin_dir, escaping, printer.vars)

    assert not ownership["ok"]
    assert not [given for given in printer.given_to_runtime_user if given.endswith("etc")]


def test_fix_ownership_chmods_without_a_runtime_user(tmp_path: Path) -> None:
    plugin_dir = tmp_path / "alpha"
    plugin_dir.mkdir()
    (plugin_dir / "run.sh").write_text("echo hi")
    (plugin_dir / "run.sh").chmod(0o600)
    phase = fix_ownership(plugin_dir, {}, {})
    assert phase["id"] == "ownership"
    chmod_item = phase["items"][0]
    assert (chmod_item["label"], chmod_item["ok"]) == ("chmod -R 755 alpha", True)
    assert all(item["ok"] for item in phase["items"])
    assert stat.S_IMODE((plugin_dir / "run.sh").stat().st_mode) == 0o755


def test_the_startup_mend_puts_right_a_plugin_an_older_daemon_left_open(
    printer: Printer, tmp_path: Path,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"], runas=KLIPPER_CLASS))
    printer.given_to_runtime_user.clear()
    printer.sealed_for_root.clear()

    mended = mend_installed_ownership(printer.plugin_root, printer.vars)

    assert mended[printer.plugin_dir.name]["ok"]
    _assert_handed_over_without_the_boot_script(printer)
    _assert_root_only(printer)
    _assert_records_root_only(printer)


def test_the_switch_off_markers_stay_root_s_so_the_runtime_user_cannot_have_recovery_put_back(
    printer: Printer, tmp_path: Path,
) -> None:
    """A runtime user who could rewrite why a plugin was switched off could make the next recovery
    switch back on a plugin the person switched off."""
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"], runas=KLIPPER_CLASS))
    markers = [printer.plugin_dir / name for name in ("deactivated.json", "recovery_failure.json")]
    for marker in markers:
        marker.write_text('{"reason": "switched off by the user"}')
    printer.given_to_runtime_user.clear()
    printer.sealed_for_root.clear()

    mend_installed_ownership(printer.plugin_root, printer.vars)

    assert not set(printer.given_to_runtime_user) & {marker.name for marker in markers}
    assert all(marker.stat().st_ino in printer.sealed_for_root for marker in markers)


def test_the_startup_mend_leaves_a_plugin_whose_manifest_cannot_be_read(tmp_path: Path) -> None:
    torn = tmp_path / "torn"
    torn.mkdir()
    (torn / "manifest.json").write_text("{half")

    assert mend_installed_ownership(tmp_path, {}) == {}


def test_reconfigure_puts_owners_right_before_root_runs_the_start_commands(
    printer: Printer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"], runas=KLIPPER_CLASS))
    steps: list[str] = []
    real_fix_ownership = reconfigurer.fix_ownership
    real_start_commands = reconfigurer.run_plugin_start_commands

    def fix_ownership_in_order(*args: object) -> dict:
        steps.append("owners")
        return real_fix_ownership(*args)  # type: ignore[arg-type]

    def start_commands_in_order(*args: object) -> tuple:
        steps.append("start commands")
        return real_start_commands(*args)  # type: ignore[arg-type]

    monkeypatch.setattr(reconfigurer, "fix_ownership", fix_ownership_in_order)
    monkeypatch.setattr(reconfigurer, "run_plugin_start_commands", start_commands_in_order)

    packages.reconfigure(PLUGIN_ID, printer.vars, NEW_SETTINGS)

    assert steps == ["owners", "start commands"]


def test_a_link_a_saved_setting_aims_at_a_system_folder_keeps_the_plugin_for_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    plugin_dir = tmp_path / "rules"
    plugin_dir.mkdir()
    (plugin_dir / "user_vars.json").write_text('{"RULES_FOLDER": "/etc/udev/rules.d"}')
    link = {"from": "files/99.rules", "to": "$RULES_FOLDER/99-cam.rules"}
    taken_back: list[Path] = []
    monkeypatch.setattr(ownership, "chown_tree",
                        lambda tree, _owner, _kept: taken_back.append(tree))
    monkeypatch.setattr(data_folders.jinni_client, "variant_facts", dict)

    phase = fix_ownership(plugin_dir, {"install": {"symlinks": [link]}}, {"RUNTIME_USER": "lava"})

    assert taken_back == [plugin_dir]
    assert "rules kept for root" in [entry["label"] for entry in phase["items"]]


def test_unreadable_saved_settings_keep_the_plugin_for_root_and_say_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    plugin_dir = tmp_path / "worker"
    plugin_dir.mkdir()
    (plugin_dir / "user_vars.json").write_text("{not json")
    taken_back: list[Path] = []
    monkeypatch.setattr(ownership, "chown_tree",
                        lambda tree, _owner, _kept: taken_back.append(tree))
    monkeypatch.setattr(data_folders.jinni_client, "variant_facts", dict)

    phase = fix_ownership(plugin_dir, {"install": {}}, {"RUNTIME_USER": "lava"})

    assert taken_back == [plugin_dir]
    assert not phase["ok"]
