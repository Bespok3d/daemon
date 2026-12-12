# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The two whole-printer ops, refused: turn every plugin off, and remove Bespok3d entirely.

Both restart the printer's core services, so both must be refused while a print is running rather
than taking the printer down under the user. These pin that refusal at the HTTP boundary the app
calls, in the tokens the app localizes.
"""
from typing import Any

import httpx
import pytest

from api import app
from core import packages
from tests.fake_owner import ISSUED_TOKEN

_A_RESTART_MID_PRINT = "/etc/init.d/S55klipper restart"
_BOTH_WHOLE_PRINTER_OPS = [("/deactivate", "deactivate_all"), ("/teardown", "teardown")]


pytestmark = pytest.mark.usefixtures("daemon_acl")


def _refusing(monkeypatch: pytest.MonkeyPatch, whole_printer_op: str, refusal: Exception) -> None:
    def refuse(*sent: object, **named: object) -> Any:
        raise refusal
    monkeypatch.setattr(packages, whole_printer_op, refuse)


async def _ask_the_printer(route: str) -> httpx.Response:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test",
    ) as client:
        return await client.post(route, headers={"Authorization": f"Bearer {ISSUED_TOKEN}"})


@pytest.mark.parametrize(("route", "whole_printer_op"), _BOTH_WHOLE_PRINTER_OPS)
async def test_a_whole_printer_op_is_refused_while_a_print_is_running(
    monkeypatch: pytest.MonkeyPatch, route: str, whole_printer_op: str,
) -> None:
    _refusing(monkeypatch, whole_printer_op,
              packages.BlockedActionError(frozenset({_A_RESTART_MID_PRINT})))

    response = await _ask_the_printer(route)

    assert response.status_code == 409
    assert response.json()["detail"] == {
        "error": "blocked", "blocked_actions": [_A_RESTART_MID_PRINT],
    }


@pytest.mark.parametrize(("route", "whole_printer_op"), _BOTH_WHOLE_PRINTER_OPS)
async def test_a_whole_printer_op_that_cannot_run_says_why_in_the_printers_words(
    monkeypatch: pytest.MonkeyPatch, route: str, whole_printer_op: str,
) -> None:
    _refusing(monkeypatch, whole_printer_op, ValueError("no plugin directory on this printer"))

    response = await _ask_the_printer(route)

    assert response.status_code == 400
    assert response.json()["detail"] == "no plugin directory on this printer"



async def test_teardown_refuses_a_jinni_too_old_to_remove_data_and_names_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _refusing(monkeypatch, "teardown", packages.IncompatiblePairError("jinni", "0.3.0", "0.2.0"))

    response = await _ask_the_printer("/teardown")

    assert response.status_code == 409
    assert response.json()["detail"] == {
        "error": "incompatible_pair", "side": "jinni", "required": "0.3.0", "running": "0.2.0",
    }


@pytest.mark.parametrize(("body", "remove_data"), [(None, False), ({"remove_data": True}, True)])
async def test_teardown_passes_the_remove_data_choice_through(
    monkeypatch: pytest.MonkeyPatch, body: dict | None, remove_data: bool,
) -> None:
    asked: list[bool] = []
    monkeypatch.setattr(packages, "teardown",
                        lambda paths, remove_data: asked.append(remove_data))

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test",
    ) as client:
        response = await client.post(
            "/teardown", json=body, headers={"Authorization": f"Bearer {ISSUED_TOKEN}"})

    assert response.status_code == 200
    assert asked == [remove_data]
