# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""An older app, which sends no coded-refusals header, is told every refusal as the printer's
English sentence; an app that sends the header gets the coded refusal it words itself.

Every plugin id here is made up; no package is installed and no device is touched.
"""
import json

import httpx
import pytest
from bespok3d_contract import CODED_REFUSALS_HEADER, REFUSAL_PREFIX, coded_refusal
from starlette.testclient import TestClient

from api import app
from api.plain_refusal_text import plain_payload, plain_refusals
from api.routes import feeds as routes_feeds
from tests.coded_refusals import decoded_refusal
from tests.fake_owner import ISSUED_TOKEN
from tests.package_fixtures import package_bytes

_A_PLUGIN = "fake-camera"
_UNLISTED_PLACEMENT = {
    "name": _A_PLUGIN, "version": "0.1.0", "permissions": [],
    "install": {"place": [{"class": "system-bin", "src": "files/bin/camera"}]},
}
_SENTENCE = "Conflicts with: fake-overlay"
_CODED = coded_refusal("conflict", {"plugins": ["fake-overlay"]}, _SENTENCE)
_NEW_APP_HEADERS = {CODED_REFUSALS_HEADER: "1"}

pytestmark = pytest.mark.usefixtures("daemon_acl")


def test_a_coded_refusal_inside_a_log_line_becomes_its_sentence() -> None:
    assert plain_refusals(f"step failed: {_CODED} (exit 1)") == f"step failed: {_SENTENCE} (exit 1)"


def test_text_after_the_prefix_that_is_not_a_refusal_is_kept() -> None:
    unreadable = f"{REFUSAL_PREFIX}{{\"code\":\"conflict\" and the rest of a log"
    assert plain_refusals(unreadable) == unreadable
    assert plain_refusals(f"{REFUSAL_PREFIX}[1, 2]") == f"{REFUSAL_PREFIX}[1, 2]"


def test_a_plugin_name_with_a_lone_surrogate_stays_sendable_as_utf8() -> None:
    odd_name = "fake-\ud800"
    refusal = coded_refusal("conflict", {"plugins": [odd_name]}, f"Conflicts with: {odd_name}")
    body = json.dumps({"detail": {"message": refusal}})
    plain_body = plain_payload(body)
    plain_body.encode("utf-8")
    assert json.loads(plain_body) == {"detail": {"message": f"Conflicts with: {odd_name}"}}
    assert plain_payload(f"failed: {refusal}") == "failed: Conflicts with: fake-\\ud800"


def test_every_refusal_in_a_json_body_becomes_its_sentence() -> None:
    body = json.dumps({"results": [{"plugin_id": "fake-camera", "reason": _CODED}], "ok": True})
    assert json.loads(plain_payload(body)) == {
        "results": [{"plugin_id": "fake-camera", "reason": _SENTENCE}], "ok": True,
    }


async def _install_refused_by_placement(
    monkeypatch: pytest.MonkeyPatch, app_headers: dict[str, str],
) -> dict:
    monkeypatch.setattr(routes_feeds.install_hub, "publish", lambda _event: None)
    package = package_bytes(_UNLISTED_PLACEMENT, {"files/bin/camera": "payload\n"})
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test",
        headers={"Authorization": f"Bearer {ISSUED_TOKEN}", **app_headers},
    ) as client:
        response = await client.post(
            "/plugins/install",
            files={"file": (f"{_A_PLUGIN}.b3", package, "application/octet-stream")},
            data={"vars_json": "{}"},
        )
    assert response.status_code == 409
    assert int(response.headers["content-length"]) == len(response.content)
    detail: dict = response.json()["detail"]
    return detail


async def test_an_older_app_is_refused_with_the_plain_sentence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coded_detail = await _install_refused_by_placement(monkeypatch, _NEW_APP_HEADERS)
    plain_detail = await _install_refused_by_placement(monkeypatch, {})

    sentence = decoded_refusal(coded_detail["message"])["message"]
    assert plain_detail == {"error": "placement", "message": sentence}
    assert REFUSAL_PREFIX not in sentence


def _first_install_feed_frame(app_headers: dict[str, str]) -> dict:
    routes_feeds.install_hub.begin()
    routes_feeds.install_hub._deliver({"type": "phase", "phase": {"id": "apply", "label": _CODED}})
    url = f"/ws/install-progress?token={ISSUED_TOKEN}"
    with TestClient(app).websocket_connect(url, headers=app_headers) as feed:
        replayed: dict = feed.receive_json()
        routes_feeds.install_hub.publish({"type": "done", "ok": False})
        feed.receive_json()
    return replayed


def test_an_older_app_reads_a_refusal_on_the_install_feed_as_its_sentence() -> None:
    assert _first_install_feed_frame({})["phase"]["label"] == _SENTENCE
    assert _first_install_feed_frame(_NEW_APP_HEADERS)["phase"]["label"] == _CODED
