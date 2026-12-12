# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Managed-service script generation has a canonical home in core.packages.services. These guard the
not-supported guard a service script honours before touching the printer and the $VAR expansion of
its command and args."""
from pathlib import Path

from core.packages import services
from tests.coded_refusals import decoded_refusal


def test_expand_service_expands_command_and_args() -> None:
    service = {"name": "feed", "command": "$BIN/run", "args": ["--port", "$PORT"]}
    expanded = services._expand_service(service, {"BIN": "/opt", "PORT": "80"})
    assert expanded["command"] == "/opt/run"
    assert expanded["args"] == ["--port", "80"]
    assert expanded["name"] == "feed"


def test_write_one_service_script_guards_unsupported_printer(tmp_path: Path) -> None:
    item = services._write_one_service_script({"name": "feed"}, tmp_path, {}, flags=set())
    assert item["ok"] is False
    assert decoded_refusal(item["label"]) == {
        "code": "managed_services_unsupported", "params": {"script": "s65feed"},
        "message": "s65feed: managed services not supported on this printer",
    }


def test_write_one_service_script_refuses_a_class_the_printer_does_not_map(tmp_path: Path) -> None:
    service = {"name": "feed", "command": "/opt/run", "runas": "web"}
    item = services._write_one_service_script(service, tmp_path, {}, flags={"managed-service"})
    assert item["ok"] is False
    assert decoded_refusal(item["label"]) == {
        "code": "service_user_unmapped", "params": {"script": "s65feed", "user": "web"},
        "message": 's65feed: this printer cannot run it as the "web" user',
    }
