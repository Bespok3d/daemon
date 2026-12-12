# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The app<->daemon JSON response contract, split by concern. Importers keep their
`from api.schemas import X`; each model lives in the sibling file for its concern (health, packages,
capabilities, lifecycle, access, selfcheck, reach, plugin_files, active_watch). The wire shapes the
app parses raw are pinned by the golden fixture shipped in the npm package @bespok3d/contract
(tests/api/test_contract_fixture.py) against that package's wire types.
"""
from .access import (
    AccessActionResponse,
    AccessClient,
    AccessClientsResponse,
    AccessIdentityBody,
    AccessRequestBody,
    AccessRequestResponse,
    PendingClient,
)
from .active_watch import ActiveWatchSetting
from .capabilities import CapabilitiesResponse, Endpoint, KernelInfo
from .health import LicenseResponse, OomReportResponse, StatusResponse
from .lifecycle import DeactivateResponse, TeardownRequest, TeardownResponse
from .packages import (
    InstallLogItem,
    InstallLogPhase,
    InstallResponse,
    ManifestWarning,
    PackResultsResponse,
    PluginConfigResponse,
    PluginDeactivateResponse,
    PluginRecoveryResult,
    ReconfigureResponse,
    UninstallResponse,
)
from .plugin_files import FileHashesResponse, RestoreFilesResponse
from .reach import WebReachBody, WebReachResponse
from .selfcheck import PluginDrift, PrinterProblem, SelfCheckResponse, SymlinkIssue

__all__ = [
    "AccessActionResponse",
    "AccessClient",
    "AccessClientsResponse",
    "AccessIdentityBody",
    "AccessRequestBody",
    "AccessRequestResponse",
    "ActiveWatchSetting",
    "CapabilitiesResponse",
    "DeactivateResponse",
    "Endpoint",
    "FileHashesResponse",
    "InstallLogItem",
    "InstallLogPhase",
    "InstallResponse",
    "ManifestWarning",
    "KernelInfo",
    "LicenseResponse",
    "OomReportResponse",
    "PackResultsResponse",
    "PendingClient",
    "PluginConfigResponse",
    "PluginDeactivateResponse",
    "PluginDrift",
    "PrinterProblem",
    "PluginRecoveryResult",
    "ReconfigureResponse",
    "RestoreFilesResponse",
    "SelfCheckResponse",
    "StatusResponse",
    "SymlinkIssue",
    "TeardownRequest",
    "TeardownResponse",
    "UninstallResponse",
    "WebReachBody",
    "WebReachResponse",
]
