# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Coded refusals in a response body or feed frame turned into the English sentence they carry.

The daemon sends this plain text to an older app, which cannot read coded refusals; see
`api.plain_refusals`.
"""

import json
import re
from typing import Any

from bespok3d_contract import REFUSAL_PREFIX

_DECODER = json.JSONDecoder()
# A refusal escapes a lone surrogate in a plugin name; read back, it is raw and cannot be sent as
# UTF-8, so the plain text escapes it again the same way.
_LONE_SURROGATE = re.compile("[\ud800-\udfff]")


def plain_refusals(text: str) -> str:
    """The text with each coded refusal in it replaced by its English sentence. A prefix not
    followed by a readable refusal is kept as it is."""
    # An index walk, not a split on the prefix: a refusal's own JSON may hold the prefix in a name.
    pieces: list[str] = []
    cursor = 0
    while (start := text.find(REFUSAL_PREFIX, cursor)) >= 0:
        replacement, cursor_after = _sentence_at(text, start)
        pieces.append(text[cursor:start] + replacement)
        cursor = cursor_after
    pieces.append(text[cursor:])
    return "".join(pieces)


def _sentence_at(text: str, start: int) -> tuple[str, int]:
    """What replaces the refusal starting at `start`, and where the text after it resumes."""
    object_start = start + len(REFUSAL_PREFIX)
    try:
        refusal, object_end = _DECODER.raw_decode(text, object_start)
    except ValueError:
        return REFUSAL_PREFIX, object_start
    message = refusal.get("message") if isinstance(refusal, dict) else None
    if not isinstance(message, str):
        return REFUSAL_PREFIX, object_start
    return message, object_end


def plain_payload(payload: str) -> str:
    """A JSON payload has its refusals inside its strings, quotes escaped, so it is read, each
    string made plain, and written back as Starlette writes JSON. Any other text is made plain."""
    if REFUSAL_PREFIX not in payload:
        return payload
    return _LONE_SURROGATE.sub(_escaped_surrogate, _plain_text(payload))


def _plain_text(payload: str) -> str:
    try:
        decoded_payload = json.loads(payload)
    except ValueError:
        return plain_refusals(payload)
    plain_json = _plain_json(decoded_payload)
    return json.dumps(plain_json, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _plain_json(decoded_payload: Any) -> Any:
    """A decoded response body or feed frame with every string in it made plain."""
    if isinstance(decoded_payload, str):
        return plain_refusals(decoded_payload)
    if isinstance(decoded_payload, list):
        return [_plain_json(entry) for entry in decoded_payload]
    if isinstance(decoded_payload, dict):
        return {key: _plain_json(field) for key, field in decoded_payload.items()}
    return decoded_payload


def _escaped_surrogate(surrogate: re.Match[str]) -> str:
    return f"\\u{ord(surrogate.group()):04x}"
