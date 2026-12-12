# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
import logging

import pytest

import api
from core import jinni_client, packages
from core.packages import ownership_mend
from core.watch.settings import WatchSettings

JINNI_CHILD = object()
PRINTER_VARS = {"BESPOK3D": "/userdata/bespok3d"}


def refuse_to_watch(settings: WatchSettings) -> None:
    raise OSError("no kernel log here")


async def test_a_watch_that_fails_to_start_is_reported_and_the_daemon_serves_on(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
) -> None:
    stopped_children: list[object] = []
    served: list[bool] = []
    monkeypatch.setattr(api, "_on_printer", True)
    monkeypatch.setattr(jinni_client, "start_jinni", lambda: JINNI_CHILD)
    monkeypatch.setattr(jinni_client, "stop_jinni", stopped_children.append)
    monkeypatch.setattr(api.watch_runner, "start", refuse_to_watch)
    with caplog.at_level(logging.ERROR, logger="api"):
        async with api.lifespan(api.app):
            served.append(True)
    assert served == [True]
    assert "the printer is not watched" in caplog.text
    assert stopped_children == [JINNI_CHILD]


def _start_on_a_printer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(api, "_on_printer", True)
    monkeypatch.setattr(jinni_client, "start_jinni", lambda: JINNI_CHILD)
    monkeypatch.setattr(jinni_client, "stop_jinni", lambda _child: None)
    monkeypatch.setattr(jinni_client, "paths", lambda: PRINTER_VARS)
    monkeypatch.setattr(api.watch_runner, "start", lambda _settings: None)
    monkeypatch.setattr(ownership_mend, "mend_installed_ownership", lambda _root, _vars: {})


async def test_cut_off_updates_are_put_right_before_the_daemon_serves(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    put_right_with: list[dict[str, str]] = []
    _start_on_a_printer(monkeypatch)
    monkeypatch.setattr(packages, "put_right_cut_off_updates", put_right_with.append)
    async with api.lifespan(api.app):
        assert put_right_with == [PRINTER_VARS]


def refuse_to_put_right(vars: dict[str, str]) -> list[dict]:
    raise OSError("the disk is read-only")


async def test_cut_off_updates_that_cannot_be_put_right_leave_the_daemon_serving(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
) -> None:
    served: list[bool] = []
    _start_on_a_printer(monkeypatch)
    monkeypatch.setattr(packages, "put_right_cut_off_updates", refuse_to_put_right)
    with caplog.at_level(logging.ERROR, logger="api"):
        async with api.lifespan(api.app):
            served.append(True)
    assert served == [True]
    assert "could not put them right" in caplog.text


async def test_plugin_owners_are_put_right_before_the_daemon_serves(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mended_with: list[tuple[object, dict[str, str]]] = []

    def record_mend(plugin_root: object, vars: dict[str, str]) -> dict[str, dict]:
        mended_with.append((plugin_root, vars))
        return {}

    _start_on_a_printer(monkeypatch)
    monkeypatch.setattr(ownership_mend, "mend_installed_ownership", record_mend)
    async with api.lifespan(api.app):
        assert mended_with == [(packages.PLUGIN_ROOT, PRINTER_VARS)]


def owners_left_wrong(_root: object, _vars: dict[str, str]) -> dict[str, dict]:
    return {"spool-worker": {"items": [{"label": "records root-only", "ok": False}]}}


async def test_plugin_owners_that_stay_wrong_are_logged_and_the_daemon_serves_on(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
) -> None:
    served: list[bool] = []
    _start_on_a_printer(monkeypatch)
    monkeypatch.setattr(ownership_mend, "mend_installed_ownership", owners_left_wrong)
    with caplog.at_level(logging.ERROR, logger="api"):
        async with api.lifespan(api.app):
            served.append(True)
    assert served == [True]
    assert "spool-worker records root-only" in caplog.text
