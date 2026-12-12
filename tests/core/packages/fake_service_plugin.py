# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A made-up plugin with a service, a data folder and links, on a fake printer.

The printer is a FakeKlipperJinni that writes boot scripts and records the commands it is asked to
run instead of running them. The runtime user is made up too: the test machine has no `lava`, so
its ids come from a fake user database, and the hand-over to it is recorded rather than done (only
root can give a file to another user).
"""

import json
import os
import types
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from core import jinni_client, packages
from protocol import ActionResult, runas_flag
from tests.fakes import FakeKlipperJinni
from tests.package_fixtures import package_bytes

PLUGIN_ID = "spool-worker"
RUNTIME_USER = "lava"
RUNTIME_UID = 4242
RUNTIME_GID = 4243
SERVICE = "worker"
BOOT_SCRIPT = f"etc/init.d/s65{SERVICE}"
AUTOSTART_LINK = f"etc/init.d/autostart/s65{SERVICE}"
DATA_FOLDER = "spool-worker-data"
SCRIPT_BODY = "#!/bin/sh\nexec /usr/bin/worker\n"
KLIPPER_CLASS = "klipper"


class ServiceJinni(FakeKlipperJinni):
    """A jinni that renders service scripts and records every command instead of running it."""

    def __init__(self) -> None:
        super().__init__()
        self.ran: list[str] = []

    def capability_flags(self) -> set[str]:
        return {"managed-service", runas_flag(KLIPPER_CLASS)}

    def render_service_script(self, service: dict, paths: dict[str, str]) -> str:
        return SCRIPT_BODY

    def run_actions(self, commands: list[str]) -> list[ActionResult]:
        self.ran.extend(commands)
        return [ActionResult(ok=True, output="") for _command in commands]


@dataclass
class Printer:
    """The fake printer a test installs on, and every hand-over to the runtime user or to root."""

    plugin_root: Path
    vars: dict[str, str]
    jinni: ServiceJinni
    given_to_runtime_user: list[str] = field(default_factory=list)
    taken_back_for_root: list[str] = field(default_factory=list)
    sealed_for_root: set[int] = field(default_factory=set)

    @property
    def plugin_dir(self) -> Path:
        return self.plugin_root / PLUGIN_ID

    @property
    def data_folder(self) -> Path:
        return Path(self.vars["BESPOK3D"]) / "var" / "lib" / DATA_FOLDER

    def link(self, name: str) -> Path:
        return Path(self.vars["BESPOK3D_KLIPPER"]) / name


@pytest.fixture
def printer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Printer:
    jinni = ServiceJinni()
    monkeypatch.setattr(jinni_client.dispatch, "get_jinni", lambda: jinni)
    plugin_root = tmp_path / "plugins"
    monkeypatch.setattr(packages, "PLUGIN_ROOT", plugin_root)
    monkeypatch.setattr(packages, "DATA_ROOT", tmp_path)
    b3d = tmp_path / "b3d"
    printer_vars = {
        "BESPOK3D": str(b3d), "BESPOK3D_KLIPPER": str(b3d / "config"), "RUNTIME_USER": RUNTIME_USER,
    }
    fake = Printer(plugin_root, printer_vars, jinni)
    _record_hand_overs(monkeypatch, fake)
    _record_seals(monkeypatch, fake.sealed_for_root)
    return fake


def _record_hand_overs(monkeypatch: pytest.MonkeyPatch, fake: Printer) -> None:
    users = {RUNTIME_USER: types.SimpleNamespace(pw_uid=RUNTIME_UID)}
    groups = {RUNTIME_USER: types.SimpleNamespace(gr_gid=RUNTIME_GID)}
    monkeypatch.setattr("pwd.getpwnam", users.__getitem__)
    monkeypatch.setattr("grp.getgrnam", groups.__getitem__)

    def record_chown(path: str | Path, uid: int, gid: int, **_where: object) -> None:
        if (uid, gid) == (RUNTIME_UID, RUNTIME_GID):
            fake.given_to_runtime_user.append(str(path))
        if (uid, gid) == (os.geteuid(), os.getegid()):
            fake.taken_back_for_root.append(str(path))

    monkeypatch.setattr(os, "chown", record_chown)


def _record_seals(monkeypatch: pytest.MonkeyPatch, sealed: set[int]) -> None:
    """Each entry given back to root, by inode: the test user already owns every file, so only the
    record shows whether the boot script and its folders were sealed at all."""
    real_fchown = os.fchown

    def record_fchown(open_fd: int, uid: int, gid: int) -> None:
        if (uid, gid) == (os.geteuid(), os.getegid()):
            sealed.add(os.fstat(open_fd).st_ino)
        real_fchown(open_fd, uid, gid)

    monkeypatch.setattr(os, "fchown", record_fchown)


def worker_manifest(version: str, links: list[str], service: bool = True,
                    runas: str | None = None) -> dict:
    """The plugin at one version: a config per name in `links` linked into Klipper's config
    folder, its data folder, and its service when `service` is set, as root unless `runas`."""
    install: dict = {
        "dirs": [], "patches": [], "start": [], "templates": [], "data": [DATA_FOLDER],
        "symlinks": [
            {"from": f"files/{name}", "to": f"$BESPOK3D_KLIPPER/{name}"} for name in links
        ],
    }
    if service:
        worker = {"name": SERVICE, "command": "/usr/bin/worker", "autostart": True}
        install["service"] = [{**worker, "runas": runas} if runas else worker]
    return {"name": PLUGIN_ID, "version": version, "install": install,
            "permissions": ["klipper-config", "managed-service"] if service else ["klipper-config"],
            "requires": {"variables": [{"name": "WORKER_PORT", "required": True}]}}


def worker_package(tmp_path: Path, manifest: dict) -> Path:
    links = [link["from"] for link in manifest["install"]["symlinks"]]
    members = {source: f"# {source} of {manifest['version']}\n" for source in links}
    package_path = tmp_path / f"{PLUGIN_ID}-{manifest['version']}.b3"
    package_path.write_bytes(package_bytes(manifest, {"files/worker.py": "run()\n", **members}))
    return package_path


def install_version(printer: Printer, tmp_path: Path, manifest: dict) -> list[dict]:
    package_path = worker_package(tmp_path, manifest)
    _plugin_id, log = packages.install(package_path, printer.vars, {"WORKER_PORT": "7912"})
    return log


def installed_version(printer: Printer) -> str:
    return str(json.loads((printer.plugin_dir / "manifest.json").read_text())["version"])
