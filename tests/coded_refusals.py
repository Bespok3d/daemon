# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reads back a coded refusal the way the app does, so a test asserts its code and parameters."""

import json
from typing import TypedDict, cast

from bespok3d_contract import REFUSAL_PREFIX


class DecodedRefusal(TypedDict):
    code: str
    params: dict[str, str | list[str]]
    message: str


def decoded_refusal(refusal_text: str | None) -> DecodedRefusal:
    """The code, parameters and English sentence a coded refusal carries."""
    if refusal_text is None or not refusal_text.startswith(REFUSAL_PREFIX):
        raise AssertionError(f"not a coded refusal: {refusal_text!r}")
    return cast(DecodedRefusal, json.loads(refusal_text.removeprefix(REFUSAL_PREFIX)))
