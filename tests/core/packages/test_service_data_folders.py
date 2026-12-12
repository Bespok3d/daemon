# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A data folder named after one of the plugin's non-root services goes, whole, to the user the
printer runs that service as, even in a plugin that also runs a root service. A folder a root
service or a start command names stays the plugin's: the service user could plant a file there
that root runs. A data folder named `daemon` is the daemon's own code, so it is never given.

Before, a plugin that also ran a root service took every data folder back for root, so its non-root
service could not write its own data; a non-root plugin gave only the data folder itself, so a file
an older daemon left in it as root stayed out of the service's reach; a data folder named `daemon`
went to the service user; and a jinni that could not name the
plugin's variant left a root plugin's folder with the runtime user.
"""

from pathlib import Path

import pytest

from core.packages import data_folders
from core.packages.ownership import fix_ownership
from tests.core.packages.fake_service_plugin import (
    DATA_FOLDER,
    KLIPPER_CLASS,
    PLUGIN_ID,
    SERVICE,
    Printer,
    install_version,
    worker_manifest,
)

KEPT_STATE = "state.json"
ROOT_SERVICE = {"name": SERVICE, "command": "/usr/bin/worker", "autostart": True}


def _data_service(runas: str | None = KLIPPER_CLASS, args: list[str] | None = None) -> dict:
    service = {"name": DATA_FOLDER, "command": "/usr/bin/sync", "args": args or [],
               "autostart": True}
    return {**service, "runas": runas} if runas else service


def _with_services(*services: dict) -> dict:
    manifest = worker_manifest("0.1.0", ["a.cfg"])
    manifest["install"]["service"] = list(services)
    return manifest


def _install_with_kept_state(printer: Printer, tmp_path: Path, manifest: dict) -> None:
    printer.data_folder.mkdir(parents=True)
    (printer.data_folder / KEPT_STATE).write_text("{}")
    install_version(printer, tmp_path, manifest)


def test_a_mixed_plugin_gives_its_non_root_service_its_own_data_folder_whole(
    printer: Printer, tmp_path: Path,
) -> None:
    _install_with_kept_state(printer, tmp_path, _with_services(ROOT_SERVICE, _data_service()))

    assert {str(printer.data_folder), KEPT_STATE} <= set(printer.given_to_runtime_user)
    assert str(printer.data_folder) not in printer.taken_back_for_root
    assert str(printer.plugin_dir) in printer.taken_back_for_root


def test_a_non_root_plugin_gives_its_service_the_files_inside_its_data_folder_too(
    printer: Printer, tmp_path: Path,
) -> None:
    _install_with_kept_state(printer, tmp_path, _with_services(_data_service()))

    assert {str(printer.data_folder), KEPT_STATE} <= set(printer.given_to_runtime_user)


def test_a_data_folder_a_root_service_names_stays_root_s_in_a_mixed_plugin(
    printer: Printer, tmp_path: Path,
) -> None:
    root_reader = {**ROOT_SERVICE, "args": [f"$BESPOK3D/var/lib/{DATA_FOLDER}/hook.sh"]}

    _install_with_kept_state(printer, tmp_path, _with_services(root_reader, _data_service()))

    assert printer.given_to_runtime_user == []
    assert str(printer.data_folder) in printer.taken_back_for_root


def test_a_data_folder_named_after_a_root_service_stays_root_s(
    printer: Printer, tmp_path: Path,
) -> None:
    _install_with_kept_state(printer, tmp_path, _with_services(_data_service(runas=None)))

    assert printer.given_to_runtime_user == []
    assert str(printer.data_folder) in printer.taken_back_for_root


def test_a_data_folder_named_daemon_is_never_given_to_a_service(
    printer: Printer, tmp_path: Path,
) -> None:
    daemon_code = Path(printer.vars["BESPOK3D"]) / "var" / "lib" / data_folders.DAEMON_FOLDER_NAME
    daemon_code.mkdir(parents=True)
    manifest = _with_services({**_data_service(), "name": data_folders.DAEMON_FOLDER_NAME})
    manifest["install"]["data"] = [data_folders.DAEMON_FOLDER_NAME]

    install_version(printer, tmp_path, manifest)

    assert str(daemon_code) not in printer.given_to_runtime_user


def _variant_unknown() -> dict:
    raise RuntimeError("the jinni is not serving")


def test_a_root_plugin_stays_root_s_when_the_jinni_cannot_name_its_variant(
    printer: Printer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    manifest = _with_services(ROOT_SERVICE)
    install_version(printer, tmp_path, manifest)
    printer.taken_back_for_root.clear()
    monkeypatch.setattr(data_folders.jinni_client, "variant_facts", _variant_unknown)

    fix_ownership(printer.plugin_dir, manifest, printer.vars)

    assert str(printer.plugin_root / PLUGIN_ID) in printer.taken_back_for_root
