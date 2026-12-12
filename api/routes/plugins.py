# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Single-plugin commands that answer the caller directly: reconfigure, deactivate, uninstall,
the config read, and the backup of the plugin's own data.

These act on ONE plugin and live under `/plugins/`. Install is next door in `plugin_install.py`,
because it streams its progress while it works; the pack commands (recover, update-batch) live
under `/packages/` in `packages.py`.
"""
import asyncio

from fastapi import APIRouter, HTTPException, Response

from core import jinni_client, packages

from ..schemas import (
    PluginConfigResponse,
    PluginDeactivateResponse,
    ReconfigureResponse,
    UninstallResponse,
)
from .refusals import dependents_detail, refusal_detail

router = APIRouter()


@router.post(
    "/plugins/{plugin_id}/reconfigure",
    response_model=ReconfigureResponse,
    summary="Re-render one plugin's config from new values and restart it",
)
async def reconfigure_plugin(plugin_id: str, supplied_vars: dict[str, object]) -> ReconfigureResponse:  # noqa: E501
    user_vars = packages.user_vars_as_text(supplied_vars)
    all_vars = packages.with_layout_winning(jinni_client.paths(), user_vars)
    try:
        packages.validate_user_vars(user_vars)
        result_id, log = await asyncio.to_thread(packages.reconfigure, plugin_id, all_vars, user_vars)  # noqa: E501
    except packages.BlockedActionError:
        raise
    except (packages.IntegrityError, packages.MissingSettingError) as exc:
        raise HTTPException(status_code=409, detail=refusal_detail(exc)) from exc
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"{type(exc).__name__}: {exc}") from exc
    return ReconfigureResponse.model_validate({"plugin_id": result_id, "ok": True, "log": log})


@router.get(
    "/plugins/{plugin_id}/config",
    response_model=PluginConfigResponse,
    summary="Read one plugin's persisted install-time user variables",
    description=(
        "Returns the user variables the plugin was installed or last reconfigured with, as "
        "persisted next to the plugin on the printer. Empty for a plugin that took none. Also "
        "lists the setting names the installed version declares, null if its manifest is "
        "unreadable."
    ),
)
async def plugin_config(plugin_id: str) -> PluginConfigResponse:
    try:
        plugin_dir = packages.contained_plugin_dir(packages.PLUGIN_ROOT, plugin_id)
    except packages.IntegrityError as exc:
        raise HTTPException(status_code=409, detail=refusal_detail(exc)) from exc
    if not plugin_dir.is_dir():
        raise HTTPException(status_code=404, detail=plugin_id)
    manifest = packages.readable_manifest(plugin_dir)
    declared = None if manifest is None else packages.declared_setting_names(manifest)
    user_vars = packages.load_user_vars(plugin_dir)
    return PluginConfigResponse(vars=user_vars, declared_settings=declared)


@router.delete(
    "/plugins/{plugin_id}",
    response_model=UninstallResponse,
    summary="Uninstall one plugin",
)
async def uninstall_plugin(
    plugin_id: str, cascade: bool = False, erase_data: bool = False,
) -> UninstallResponse:
    try:
        removed = await asyncio.to_thread(packages.uninstall, plugin_id, jinni_client.paths(), cascade, erase_data)  # noqa: E501
    except packages.DependentsError as exc:
        raise HTTPException(status_code=409, detail=dependents_detail(exc)) from exc
    except packages.IntegrityError as exc:
        raise HTTPException(status_code=409, detail=refusal_detail(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return UninstallResponse(ok=True, removed=removed)


@router.post(
    "/plugins/{plugin_id}/deactivate",
    response_model=PluginDeactivateResponse,
    summary="Deactivate one plugin, keeping its files",
)
async def deactivate_plugin(plugin_id: str, cascade: bool = False) -> PluginDeactivateResponse:
    try:
        deactivated = await asyncio.to_thread(packages.deactivate, plugin_id, jinni_client.paths(), cascade)  # noqa: E501
    except packages.DependentsError as exc:
        raise HTTPException(status_code=409, detail=dependents_detail(exc)) from exc
    except packages.BlockedActionError as exc:
        raise HTTPException(status_code=409, detail=refusal_detail(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return PluginDeactivateResponse(ok=True, deactivated=deactivated)


@router.get(
    "/plugins/{plugin_id}/data-archive",
    response_class=Response,
    responses={200: {"content": {"application/gzip": {}}}},
    summary="One plugin's own data folders as a gzipped tar, for the user's backup",
)
async def plugin_data_archive(plugin_id: str) -> Response:
    try:
        archive = await asyncio.to_thread(_packed_plugin_data, plugin_id)
    except packages.IntegrityError as exc:
        raise HTTPException(status_code=409, detail=refusal_detail(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail={"error": "not-installed", "plugin_id": plugin_id}) from exc  # noqa: E501
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if archive is None:
        raise HTTPException(status_code=404, detail={"error": "no-data", "plugin_id": plugin_id})
    return Response(content=archive, media_type="application/gzip")


def _packed_plugin_data(plugin_id: str) -> bytes | None:
    data_folders = packages.own_data_folders(packages.PLUGIN_ROOT, plugin_id, jinni_client.paths())
    return packages.pack_data_folders(data_folders)
