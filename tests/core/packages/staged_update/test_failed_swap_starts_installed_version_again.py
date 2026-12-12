# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A stop or a swap that fails leaves the installed version in place and running again at once.

Before, a stop that failed skipped the restart altogether, and a failed swap started again only the
boot scripts it had stopped: a plugin's own `stop` commands stayed stopped until the next boot.
"""

from pathlib import Path

import pytest

from core.packages.staged_update import staged_install
from protocol import ActionResult, ProtocolError
from tests.core.packages.fake_service_plugin import (
    AUTOSTART_LINK,
    Printer,
    install_version,
    installed_version,
    worker_manifest,
)

OWN_STOP = "/usr/bin/worker-ctl stop"
OWN_START = "/usr/bin/worker-ctl start"


def _swap_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    def swap_refused(*_args: object) -> None:
        raise ValueError("the new version could not take the installed one's place")

    monkeypatch.setattr(staged_install, "swap_in", swap_refused)


def _with_own_stop(manifest: dict) -> dict:
    manifest["install"]["start"] = [OWN_START]
    return {**manifest, "stop": [OWN_STOP]}


def test_a_swap_that_fails_starts_the_services_it_stopped_again(
    printer: Printer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"]))
    autostart = Path(printer.vars["BESPOK3D"]) / AUTOSTART_LINK
    _swap_refused(monkeypatch)

    with pytest.raises(ValueError, match="could not take"):
        install_version(printer, tmp_path, worker_manifest("0.2.0", ["a.cfg"], service=False))

    stop_at = printer.jinni.ran.index(f"{autostart} stop")
    assert f"{autostart} restart" in printer.jinni.ran[stop_at + 1:]
    assert installed_version(printer) == "0.1.0"


@pytest.mark.usefixtures("permission_check_off")
def test_a_swap_that_fails_starts_again_what_the_plugins_own_stop_stopped(
    printer: Printer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_version(printer, tmp_path, _with_own_stop(worker_manifest("0.1.0", ["a.cfg"])))
    _swap_refused(monkeypatch)

    with pytest.raises(ValueError, match="could not take"):
        install_version(printer, tmp_path, worker_manifest("0.2.0", ["a.cfg"]))

    stop_at = printer.jinni.ran.index(OWN_STOP)
    assert OWN_START in printer.jinni.ran[stop_at + 1:]


def test_a_stop_that_fails_still_starts_the_installed_version_again(
    printer: Printer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"]))
    autostart = Path(printer.vars["BESPOK3D"]) / AUTOSTART_LINK
    recorded_run = printer.jinni.run_actions

    def stop_cut_off(commands: list[str]) -> list[ActionResult]:
        results = recorded_run(commands)
        if f"{autostart} stop" in commands:
            raise ProtocolError("the jinni stopped answering")
        return results

    monkeypatch.setattr(printer.jinni, "run_actions", stop_cut_off)

    with pytest.raises(ProtocolError):
        install_version(printer, tmp_path, worker_manifest("0.2.0", ["a.cfg"], service=False))

    stop_at = printer.jinni.ran.index(f"{autostart} stop")
    assert f"{autostart} restart" in printer.jinni.ran[stop_at + 1:]
    assert installed_version(printer) == "0.1.0"
