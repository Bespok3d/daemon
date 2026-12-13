# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the app reaches for when the user removes a plugin and asks for its data to go too, and
when the user backs that data up first. The uninstall carries the erase only when the app asks for
it; the backup answers the archive itself, a 404 the app turns into "nothing to back up" when the
plugin has no data there, and a refusal for an id that names something outside the plugin tree.

Before, the uninstall had no erase option and there was no backup call.

Every plugin id here is made up; the package calls are stood in for, so no device is touched.
"""
from typing import NoReturn

import httpx
import pytest

from api import app
from core import packages as package_ops
from core.packages.integrity import ESCAPING_PLUGIN_ID, IntegrityError
from tests.fake_owner import ISSUED_TOKEN

_A_PLUGIN = "fake-remote"
_AN_ARCHIVE = b"\x1f\x8b fake gzip bytes"

pytestmark = pytest.mark.usefixtures("daemon_acl")


@pytest.fixture
def app_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test",
                             headers={"Authorization": f"Bearer {ISSUED_TOKEN}"})


def _uninstall_recorder(monkeypatch: pytest.MonkeyPatch) -> list[tuple]:
    calls: list[tuple] = []

    def record(*sent: object) -> list[str]:
        calls.append(sent)
        return [_A_PLUGIN]
    monkeypatch.setattr(package_ops, "uninstall", record)
    return calls


def _archive_of(monkeypatch: pytest.MonkeyPatch, archive: bytes | None) -> None:
    monkeypatch.setattr(package_ops, "own_data_folders", lambda *sent: [])
    monkeypatch.setattr(package_ops, "pack_data_folders", lambda data_folders: archive)


async def test_the_uninstall_erases_the_data_only_when_the_app_asks(
    monkeypatch: pytest.MonkeyPatch, app_client: httpx.AsyncClient,
) -> None:
    calls = _uninstall_recorder(monkeypatch)

    kept = await app_client.delete(f"/plugins/{_A_PLUGIN}")
    erased = await app_client.delete(f"/plugins/{_A_PLUGIN}?erase_data=true")

    assert kept.status_code == erased.status_code == 200
    assert [call[-1] for call in calls] == [False, True]


async def test_the_backup_answers_the_archive_itself(
    monkeypatch: pytest.MonkeyPatch, app_client: httpx.AsyncClient,
) -> None:
    _archive_of(monkeypatch, _AN_ARCHIVE)

    response = await app_client.get(f"/plugins/{_A_PLUGIN}/data-archive")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/gzip"
    assert response.content == _AN_ARCHIVE


async def test_a_plugin_with_no_data_there_has_nothing_to_back_up(
    monkeypatch: pytest.MonkeyPatch, app_client: httpx.AsyncClient,
) -> None:
    _archive_of(monkeypatch, None)

    response = await app_client.get(f"/plugins/{_A_PLUGIN}/data-archive")

    assert response.status_code == 404
    assert response.json()["detail"] == {"error": "no-data", "plugin_id": _A_PLUGIN}


async def test_a_data_name_outside_the_data_folder_is_a_bad_request(
    monkeypatch: pytest.MonkeyPatch, app_client: httpx.AsyncClient,
) -> None:
    def refuse(*sent: object) -> NoReturn:
        raise ValueError("../etc: not one plain folder name inside the data folder")
    monkeypatch.setattr(package_ops, "own_data_folders", refuse)

    response = await app_client.get(f"/plugins/{_A_PLUGIN}/data-archive")

    assert response.status_code == 400


async def test_an_id_naming_something_outside_the_plugin_tree_is_refused(
    monkeypatch: pytest.MonkeyPatch, app_client: httpx.AsyncClient,
) -> None:
    def refuse(*sent: object) -> NoReturn:
        raise IntegrityError("..", ESCAPING_PLUGIN_ID, [".."])
    monkeypatch.setattr(package_ops, "own_data_folders", refuse)

    response = await app_client.get(f"/plugins/{_A_PLUGIN}/data-archive")

    assert response.status_code == 409


async def test_a_plugin_that_is_not_installed_has_nothing_to_back_up(
    monkeypatch: pytest.MonkeyPatch, app_client: httpx.AsyncClient,
) -> None:
    def refuse(*sent: object) -> NoReturn:
        raise FileNotFoundError(f"{_A_PLUGIN} is not installed")
    monkeypatch.setattr(package_ops, "own_data_folders", refuse)

    response = await app_client.get(f"/plugins/{_A_PLUGIN}/data-archive")

    assert response.status_code == 404
    assert response.json()["detail"] == {"error": "not-installed", "plugin_id": _A_PLUGIN}


async def test_data_too_large_to_back_up_is_a_bad_request(
    monkeypatch: pytest.MonkeyPatch, app_client: httpx.AsyncClient,
) -> None:
    def refuse(data_folders: object) -> NoReturn:
        raise ValueError("its data is larger than 64 MB, too large to back up from the app")
    monkeypatch.setattr(package_ops, "own_data_folders", lambda *sent: [])
    monkeypatch.setattr(package_ops, "pack_data_folders", refuse)

    response = await app_client.get(f"/plugins/{_A_PLUGIN}/data-archive")

    assert response.status_code == 400
