# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from core import jinni_client, packages
from core.data_root import DATA_ROOT
from core.packages import BlockedActionError, ownership_mend
from core.printer_identity import ensure_printer_uuid
from core.watch.settings import load_settings

from .middleware import BearerTokenMiddleware
from .plain_refusals import PlainRefusalsMiddleware
from .routes import router
from .routes.active_watch import watch_runner
from .routes.refusals import refusal_detail

# Where daemon.py puts the enrollment certificate, under whatever data root this printer uses.
# Its presence is how the daemon tells a printer from a dev run, so it has to follow the root.
_CERT_FILE = DATA_ROOT / "etc/daemon/server.crt"
_on_printer = _CERT_FILE.exists()

_log = logging.getLogger(__name__)


def _put_right_cut_off_updates() -> None:
    """An update a crash or a power cut stopped part way is put right before anything else runs.
    A failure here must not keep the daemon from serving: the app still has to reach the printer."""
    try:
        packages.put_right_cut_off_updates(jinni_client.paths())
    except BlockedActionError:
        _log.info("cut-off updates: a print is running, they are put right at the next start")
    except Exception:  # noqa: BLE001 - the daemon serves on, the slots stay for the next start
        _log.exception("cut-off updates: could not put them right")


def _mend_plugin_ownership() -> None:
    """A plugin an older daemon left open to the runtime user is mended before anything else runs.
    A failure is logged and the daemon serves on: the plugin is mended again at the next start."""
    try:
        phase_by_plugin = ownership_mend.mend_installed_ownership(
            packages.PLUGIN_ROOT, jinni_client.paths(),
        )
    except Exception:  # noqa: BLE001 - the daemon serves on, the mend runs again at the next start
        _log.exception("plugin owners: could not put them right")
        return
    failed = [f"{plugin_id} {step['label']}" for plugin_id, owned in phase_by_plugin.items()
              for step in owned["items"] if not step["ok"]]
    if failed:
        _log.error("plugin owners: not put right: %s", ", ".join(failed))


def _start_watch() -> None:
    """The watch is one feature: when it cannot start, the daemon serves on without it, so the app
    can still reach, recover and set up the printer."""
    try:
        watch_runner.start(load_settings())
    except (OSError, RuntimeError):
        _log.exception("active watch: could not start, the printer is not watched")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # The printer uuid is minted only where a persistent data root exists (a printer, the dev
    # serve's temp root); a bare test run has nowhere durable to keep it, /status reports null.
    if DATA_ROOT.is_dir():
        await asyncio.to_thread(ensure_printer_uuid)
    # On the printer the daemon spawns and parents the jinni child, then talks to it over the socket
    # (ADR-0037); the child does its own startup scripts and background tasks. In dev the seam stays
    # in-process. The spawn blocks on the handshake, so it runs off the event loop.
    process = await asyncio.to_thread(jinni_client.start_jinni) if _on_printer else None
    try:
        # Both need the printer: the put-back runs plugins' commands through the jinni, and the
        # watch reads the printer's own kernel log. So they run only where the jinni child does.
        if process is not None:
            await asyncio.to_thread(_put_right_cut_off_updates)
            await asyncio.to_thread(_mend_plugin_ownership)
            await asyncio.to_thread(_start_watch)
        yield
    finally:
        await asyncio.to_thread(watch_runner.stop)
        if process is not None:
            jinni_client.stop_jinni(process)


app = FastAPI(
    title="Bespok3d daemon",
    version="0.1.0",
    description=(
        "On-printer daemon for the Bespok3d plugin manager. "
        "All routes require `Authorization: Bearer <token>`."
    ),
    docs_url=None if _on_printer else "/docs",
    redoc_url=None if _on_printer else "/redoc",
    lifespan=lifespan,
)
# Added first, so it runs inside the token check and sees each route's response whole.
app.add_middleware(PlainRefusalsMiddleware)
app.add_middleware(BearerTokenMiddleware)
app.include_router(router)


@app.exception_handler(BlockedActionError)
async def blocked_action_handler(_request: Request, exc: BlockedActionError) -> JSONResponse:
    """A refused op carries blocked-action TOKENS, never prose; the app localizes them."""
    return JSONResponse(status_code=409, content=refusal_detail(exc))
