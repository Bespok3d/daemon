# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""After every path that writes a plugin, its data folders belong to the runtime user and its
startup script belongs to root, with no folder on the way to it the runtime user can write.

Before, the whole plugin folder was given to the runtime user, startup script included, so a
service running as that user could change the script root runs at boot; and the data folders under
`$BESPOK3D/var/lib` stayed root's, so the same service could not write its own data.
"""

import io
import os
import stat
import zipfile
from collections.abc import Callable
from pathlib import Path

import pytest

from core import packages
from core.packages.manifest import readable_manifest
from core.packages.ownership import fix_ownership
from core.packages.recovery.reapply import ServiceLedger, recover_one
from core.packages.restore import restore_files
from tests.core.packages.fake_service_plugin import (
    BOOT_SCRIPT,
    PLUGIN_ID,
    Printer,
    install_version,
    worker_manifest,
    worker_package,
)

RUNTIME_WRITABLE = 0o022
NEW_SETTINGS = {"WORKER_PORT": "7913"}


def _update(printer: Printer, tmp_path: Path) -> None:
    install_version(printer, tmp_path, worker_manifest("0.2.0", ["a.cfg"]))


def _batch_update(printer: Printer, tmp_path: Path) -> None:
    update = worker_package(tmp_path, worker_manifest("0.2.0", ["a.cfg"]))
    results = packages.update_batch(printer.vars, [update], {PLUGIN_ID: NEW_SETTINGS})
    assert all(result["ok"] for result in results)


def _reconfigure(printer: Printer, _tmp_path: Path) -> None:
    packages.reconfigure(PLUGIN_ID, printer.vars, NEW_SETTINGS)


def _restore(printer: Printer, _tmp_path: Path) -> None:
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as restore_zip:
        restore_zip.writestr("files/worker.py", "run()\n")
    archive.seek(0)
    installed = readable_manifest(printer.plugin_dir)
    assert installed is not None
    restore_files(printer.plugin_dir, installed, archive, printer.vars)


def _recover_after_an_older_daemon(printer: Printer, _tmp_path: Path) -> None:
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
    assert not given & {"s65worker", "init.d", "etc", str(printer.plugin_dir)}


def test_install_gives_the_data_folder_to_the_runtime_user_even_one_left_by_an_older_install(
    printer: Printer, tmp_path: Path,
) -> None:
    printer.data_folder.mkdir(parents=True)

    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"]))

    assert str(printer.data_folder) in printer.given_to_runtime_user
    _assert_handed_over_without_the_boot_script(printer)
    _assert_root_only(printer)


@pytest.mark.parametrize("rewrite", [
    _update, _batch_update, _reconfigure, _restore, _recover_after_an_older_daemon,
])
def test_every_rewrite_keeps_the_startup_script_root_only(
    printer: Printer, tmp_path: Path, rewrite: Callable[[Printer, Path], None],
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"]))
    printer.given_to_runtime_user.clear()
    printer.sealed_for_root.clear()

    rewrite(printer, tmp_path)

    _assert_handed_over_without_the_boot_script(printer)
    _assert_root_only(printer)


def test_a_data_name_that_leaves_the_data_folder_is_never_given_away(
    printer: Printer, tmp_path: Path,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"]))
    escaping = worker_manifest("0.1.0", ["a.cfg"])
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
