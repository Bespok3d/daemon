# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""An older app gets every refusal as the printer's English sentence, never as a coded refusal.

An app that reads coded refusals says so with the `CODED_REFUSALS_HEADER` on every request and
websocket. An older app sends no such header and would show the code's raw text, so for it every
coded refusal leaving the daemon, in a response body or a feed frame, is replaced by the English
sentence it carries. One place covers every route and feed, so a new refusal cannot miss it.
"""

from functools import partial

from bespok3d_contract import CODED_REFUSALS_HEADER
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from api.plain_refusal_text import plain_payload

_CODED_HEADER_KEY = CODED_REFUSALS_HEADER.lower().encode("latin-1")
_TEXT_CONTENT_TYPES = (b"application/json", b"text/")


def _reads_coded_refusals(scope: Scope) -> bool:
    return any(name.lower() == _CODED_HEADER_KEY for name, _value in scope["headers"])


class PlainRefusalsMiddleware:
    """Added inside the token check: that one streams the body on in chunks, while a route's own
    response arrives here whole, so its body can be rewritten in one piece."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket") or _reads_coded_refusals(scope):
            await self.app(scope, receive, send)
            return
        if scope["type"] == "websocket":
            await self.app(scope, receive, partial(_send_plain_frame, send))
            return
        await self.app(scope, receive, _PlainResponseSender(send))


async def _send_plain_frame(send: Send, message: Message) -> None:
    if message["type"] == "websocket.send" and message.get("text"):
        message = {**message, "text": plain_payload(message["text"])}
    await send(message)


class _PlainResponseSender:
    """Holds the response start until the body comes, since a rewritten body changes its length."""

    def __init__(self, send: Send) -> None:
        self._send = send
        self._held_start: Message | None = None

    async def __call__(self, message: Message) -> None:
        if message["type"] == "http.response.start":
            self._held_start = message
            return
        start, self._held_start = self._held_start, None
        if start is None:
            await self._send(message)
            return
        if not _is_whole_text_body(start, message):
            await self._send(start)
            await self._send(message)
            return
        await self._send_plain_body(start, message)

    async def _send_plain_body(self, start: Message, message: Message) -> None:
        body: bytes = message.get("body", b"")
        try:
            plain_body = plain_payload(body.decode("utf-8")).encode("utf-8")
        except UnicodeDecodeError:
            plain_body = body
        await self._send(_with_content_length(start, len(plain_body)))
        await self._send({**message, "body": plain_body})


def _is_whole_text_body(start: Message, message: Message) -> bool:
    if message["type"] != "http.response.body" or message.get("more_body", False):
        return False
    content_type: bytes = dict(start.get("headers", [])).get(b"content-type", b"")
    return content_type.startswith(_TEXT_CONTENT_TYPES)


def _with_content_length(start: Message, length: int) -> Message:
    headers = [(name, value) for name, value in start.get("headers", [])
               if name.lower() != b"content-length"]
    return {**start, "headers": [*headers, (b"content-length", str(length).encode("latin-1"))]}
