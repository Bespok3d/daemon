<!-- SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors -->
<!-- SPDX-License-Identifier: AGPL-3.0-or-later -->

# Install and update: what the printer will and will not accept

An install puts a plugin on the printer that was not there. An update replaces one that was. They
differ in what they do to a plugin already on the printer, **never in what the printer is willing to
hold**. This document is the checks, in the order they run, and what a refusal leaves behind.

## An update runs the install checks

`core/packages/updater.py` and `core/packages/installer_batch.py` are the same three steps:

    plan_batch(...)  ->  settle_refusals(...)  ->  run_batch(..., OperationKind.UPDATE | INSTALL)

`settle_refusals()` (`core/packages/batch_refusals.py`) is the shared step. There is no update path
that skips it and no relaxed variant of it. An update that would leave the printer holding a
combination it would have refused at install time is refused.

Guarded by `tests/core/packages/test_packages_update_refusals.py`:

| Test | What it holds |
| --- | --- |
| `test_an_update_needing_an_absent_service_is_refused_with_nothing_written` | a new version that starts requiring a service nothing provides does not land |
| `test_an_update_excluding_an_installed_plugin_is_refused_with_nothing_written` | a new version that starts conflicting with an installed plugin does not land |
| `test_a_sibling_in_the_same_update_supplies_the_service` | a requirement met by another package in the same batch counts as met |

## The version floors

Two floors, no ceilings. A pair is refused only when it is provably bad; a version that cannot be
read is never a refusal.

| Floor | Declared in | Enforced by | Meaning |
| --- | --- | --- | --- |
| Package needs this daemon | `min_daemon_version` in the package manifest | `guard_daemon_reaches_the_package_floor()` in `core/packages/pair_guard.py`, called from `unpack_package()` before a byte is extracted | the printer refuses a package written for a newer daemon than it runs |
| Daemon needs this jinni | `MIN_JINNI_VERSION` in `version.py`, served on `/capabilities` as `min_jinni_version` | `guard_compatible_pair()` in `core/packages/pair_guard.py` | the daemon will not drive an adapter jinni older than it was built against |

The refusal carries WHICH SIDE is behind and both version numbers as machine values
(`IncompatiblePairError`). The daemon never writes the sentence a user reads; the client localizes it
(ADR-0037). Tests: `tests/core/test_daemon_floor_guard.py`, `tests/core/test_pair_guard.py`.

`core/packages/daemon_services.py` is the same idea for a capability rather than a number. A name in
`DAEMON_SERVICES` is a service the daemon build supplies itself, so a package can `require` it and an
older daemon refuses that package for an unmet requirement instead of installing something it cannot
honour. A name is added by the release that starts honouring the capability and is never removed.
Today the set holds one name, `migrate-patch`.

## Every refusal

A single op answers a `PlacementError` with 409 `placement` and its `message`, the same text a
batch row carries as its reason. That text is a coded refusal (`coded_refusal()` from
`bespok3d-contract`): a code, the names it is about, and the English sentence, so the app writes the
sentence in the user's language and shows the English one only for a code it does not know. The
batch conflict and requirement reasons, a plugin left out because one it needs did not land, and the
managed-service, service-user and kernel-module refusals in a phase row are coded the same way.

Only an app that sends the `X-Bespok3d-Coded-Refusals` header (`CODED_REFUSALS_HEADER`) gets the
coded text. An older app sends none, so `api/plain_refusals.py` swaps every coded refusal in its
responses and feed frames for the English sentence alone, and it never shows the code.

| Refused when | Error | Where | Runs |
| --- | --- | --- | --- |
| A print is running or paused and the op needs a blocked action | `BlockedActionError` | `print_guard.py` | before extraction |
| The package asks for a newer daemon than this printer runs | `IncompatiblePairError` (daemon side) | `pair_guard.py` | before extraction |
| The jinni is older than this daemon will drive | `IncompatiblePairError` (jinni side) | `pair_guard.py` | before the op |
| The package does not fit the printer's free space | `ValueError` | `unpacked_size.py` | before extraction |
| The zip carries a member the manifest does not declare, or one whose path escapes the plugin directory or has a `..` in it (the zip write drops a `..`, so such a name is written somewhere else than where it was checked) | `IntegrityError` | `archive.py` | during extraction |
| The zip leaves out a file the manifest lists, and the printer does not already hold that file as the plugin's own regular file, reached through no link, with one hard link and the listed sha256, that writing the zip would not unlink (checked by inode, so a directory entry spelled `./` or `//` counts; a kept file the printer cannot read counts as missing; a doc file and a template's render target may always be left out) | `IntegrityError` (`MISSING_MEMBER`) | `partial_package.py` | before extraction |
| A member unpacks to more than it declared, or the write fails part way through | `ValueError` | `extraction.py` | during extraction |
| A placed file's sha256 does not match the manifest | `IntegrityError` (`CHECKSUM_MISMATCH`) | `file_drift.py` | after extraction |
| The package's Python dependencies were never baked into it | `ValueError` | `baked_deps.py` | after extraction |
| The package conflicts with an installed plugin | `ConflictError` | `batch_refusals.py` (batch), `install_refusals.py` (single) | batch: before extraction |
| The package places a file where an installed plugin, or one picked earlier in the same batch, already places one (same placement class and file name, on any variant) | `ConflictError` | `placement_refusals.py`, used by `batch_refusals.py` and `install_refusals.py` | batch: before extraction |
| The package's `permissions` list leaves out a class it places or instruments (on any variant), `managed-service` while it declares a `service`, or `restart` while it declares a `restart`, or an older-format entry needs a permission it leaves out: a link to a file directly in Klipper's config folder (`klipper-config`), into the autostart folder under an `s65` name or a start, stop or restart of the plugin's own service (`managed-service`), to a `<name>.rules` file in `/etc/udev/rules.d` (`udev-rule`), at `/home/<the jinni's RUNTIME_USER>/<plugin id>` (`web-asset`), or a restart of a printer or Bespok3d service in an init.d folder (`restart`). Links, directories and templates inside the plugin's own folder need nothing; any other older-format entry, a patch included, is refused, and so is every older-format entry of a plugin whose declared settings are named `BESPOK3D...` or ship a default the user could not type, the value filled in for a switch or a dropdown with no default included (`legacy_settings.py`). Recovery after a firmware update never runs it, so an installed plugin is not switched off by it | `PlacementError` | `permission_refusal.py` (older format in `legacy_permissions.py`), used by `archive.py` (every unpack) and `batch_refusals.py` (before a batch starts) | before extraction |
| The package places a web interface module (`ui-module`) on a printer whose adapter does not advertise `ui-modules`, or under a name other than `{plugin-id}.mjs` | `PlacementError` | `placement_refusals.py`, used by `batch_refusals.py` and `install_refusals.py` | batch: before extraction |
| An install section is not the list the install reads (`install` not an object, a section or the manifest's `stop` not a list, or an entry not an object in `place`, `instrument`, `service`, `kmodule`, `symlinks`, `templates`, `patches`, or not text in `start`, `dirs`, `restart`, `data`), or a place or instrument entry's `variants` is not a list of variants (text, a single object, or a list holding anything else). In a batch only that plugin is refused, and the plugins in it that need it are left out | `PlacementError` | `unreadable_install.py` (shape in `install_shape.py`), used by `archive.py` (every unpack, before the print guard) and `batch_refusals.py` (before a batch starts) | before extraction |
| A settings list is not one the printer can read (a list left out or null reads as empty): `requires` not an object, `requires.variables` or `config` not a list, or an entry in them not an object or without a name that is non-blank text (`name` in a variable, `key` in a `config` field). In a batch only that plugin is refused. A settings change on such a plugin already installed is refused too (400 with the message). Recovery after a firmware update switches such a plugin off and recovers the others | `PlacementError` | `settings_shape.py`, used by `archive.py` (every unpack), `batch_refusals.py` (before a batch starts) and `reconfigurer.py` (before the settings are filled in) | before extraction |
| A service declares a `runas` class other than `root` that the printer's adapter does not advertise as `runas:<class>` | `PlacementError` | `runas_refusal.py`, used by `batch_refusals.py` and `install_refusals.py` | batch: before extraction |
| A service the package requires is provided by nothing installed and by no sibling in the batch | `RequirementError` | `batch_refusals.py`, `install_refusals.py` | batch: before extraction |
| A setting the manifest marks required (any `required` value JavaScript reads as true, `"true"` as text included, bespok3d-contract's `is_required_setting`, in `requires.variables`, or in a `config` field, one locked with `userEditable: false` included, since the lock applies only after install) arrived with no value and has no default (a switch or a dropdown has one even when the manifest declares none: its off value, or its first option, the value the app's form starts it at, also when its default is null or not plain text, a number or a switch state; any other setting with no default starts empty, as on the app's form; a number is written as the app writes it; all of it bespok3d-contract's `starting_setting_text` and `setting_as_text`, the rule the app uses too) (a single op answers 409 `missing_setting` with the names; a batch row's reason is `missing_setting: ` then the names as a JSON list, both spelled by bespok3d-contract) | `MissingSettingError` | `required_settings.py` | after extraction |
| A person asks to uninstall or deactivate a plugin other installed plugins depend on | `DependentsError` | `uninstaller.py`, `deactivator.py`, `batch_uninstaller.py` | on request |

A plugin that needs a capability only a newer daemon has (for example a new `runas` class) is published on Staging. It moves to Live when the daemon release that adds the capability goes Live.

The size check is **free space on the printer's own disk minus a 32 MB reserve**
(`FREE_SPACE_RESERVE_BYTES`), measured against the sizes the zip declares for its members. It is not a
fixed number of megabytes, so the same package can fit one printer and be refused by another.

**`DependentsError` is a refusal only when a person asked.** The self-heal path calls
`deactivate_with_dependents()` (`core/packages/deactivator.py`), which cascades loudly through the
dependents instead of refusing, because a printer that has already broken must end up usable rather
than blocked on a dependency graph.

## The settings an update applies

An update applies the settings the app sends, with the new version's default for each one it does
not send (`with_declared_defaults()` in `core/packages/user_vars.py`). One empty value gives way: an
empty value nobody chose, the one the app's form and the daemon write by themselves for a setting
that starts empty. A newer version that declares a default for that setting fills the default in
(`core/packages/untouched_blanks.py`). An empty value the user chose, by clearing a typed value or
a default, stays, as does any typed value.

The saved settings alone cannot tell the two blanks apart, so every install, update and reconfigure
writes `untouched_blanks.json` beside `user_vars.json`: the names of the settings saved empty that
nobody chose (`core/packages/blank_record.py`). A sent empty value is nobody's choice when that
record names it, or, for a setting not saved before, when the version applied starts it empty.
Settings saved before the record existed take a blank as nobody's choice where the installed
version starts that setting empty; an installed manifest that cannot be read leaves every blank to
the user. The record is a daemon record like the settings: root's, and copied, not linked, into an
update's staged copy, so a failed update puts it back as it was.

## What a refused update does not touch

**A package is never unpacked over the installed version.** It is unpacked into a staging folder
beside the plugin root (`core/packages/staged_update/staging.py`), with the installed version's own state (the
settings the user typed, the data the plugin saved in its folder, the stock originals under
`patches_orig/` and `symlink_orig/`) hard-linked across (`core/packages/carry.py`). Every check runs
on that staged copy. What the installed version shipped and the new one no longer lists is not
carried, and neither are boot scripts and rendered templates: the install writes those again.

**Any refusal or failure before the swap drops the staged copy and nothing else**
(`dropped_on_refusal()`). That is every refusal in the table above, a write that fails part way
through, and a required setting left empty. The installed version, its placed files, its settings
and its stock originals stay exactly as they were, and the settings are saved only after the swap.
A first install has nothing installed to keep, so its refusal leaves nothing behind.

The settings, `wiring.json`, the stock originals and the link backups are copied across, not
hard-linked: the daemon rewrites them in place while it installs, and the installed version must
keep its own until the update has worked.

A template the package left out is copied too, through folders opened without following a link
(`core/packages/template_copies.py`): the render reads a template only as a file with one link, and
a hard link carried across would have a second name in the installed folder.

The installed version's services keep running while the package is checked, so just before the
swap the carry runs again: a file one of them made, or replaced with a new file under the same
name, since the staged copy was filled is carried across too.

**The swap is two renames on the same disk** (`swap_in()`): the installed folder moves into its
replaced slot, the staged one takes its name. If the second rename fails, the installed folder is
put back. If stopping the installed services or the swap fails, the whole installed version starts
again at once: its kernel modules load, its start commands run and its services restart.

**The installed version stays in its replaced slot until the update has fully worked.** Then
`keep_new_version()` drops it. A failure in the install phases after the swap (a failing start
command, for example), in a single install or in a batch, puts it back (`core/packages/staged_update/rollback.py`):
the new version is switched off and moves into the rolled-back slot, the replaced version takes its
name again and is re-applied the way a recovery re-applies a plugin, its services start again at
once, and the rolled-back slot is dropped last. Each of these steps reports its error as a failed
phase rather than raising (`core/packages/staged_update/update_outcome.py`), so one failing step
never leaves the update half settled.

**A slot still there when the daemon starts is an update a crash or a power loss cut off.** The
startup puts each one back the same way (`core/packages/staged_update/cut_off_updates.py`) before it serves. While
a print runs this waits for the next start. Until it is put right, an install, an uninstall (single
or in a batch, and of a plugin that depends on it) and a settings change of that plugin are refused
(`refuse_while_cut_off()`): the put-right would bring the replaced version back over what they did.

Guarded by `tests/core/packages/test_update_refusal_keeps_installed_version.py`,
and, under `tests/core/packages/staged_update/`, `test_failed_update_puts_old_version_back.py`,
`test_batch_update_puts_old_version_back.py`, `test_failed_swap_starts_installed_version_again.py`,
`test_update_settle_errors_put_old_version_back.py`, `test_cut_off_update_put_right_at_start.py` and
`test_cut_off_update_refuses_changes.py`.

## What an update takes off the printer

The new version's install places everything it lists. Before the swap,
`core/packages/staged_update/staged_install.py` works out what the installed version placed and the new one does
not, and takes it off:

- a service the new version dropped is stopped while its files are still there;
- a link or an autostart link the new version dropped is unwired through the jinni, which puts back
  the stock file it moved aside, and its step leaves `wiring.json`;
- a link `wiring.json` records and the old manifest no longer lists goes the same way.

A link another plugin has taken over since is left alone. Deactivate and uninstall go by the
manifest and by `wiring.json` together, so a recorded link is removed even when the manifest no
longer lists it or cannot be read.

Guarded by `tests/core/packages/test_update_drops_what_the_new_version_dropped.py`.

## Who owns what a plugin places

Install, update, batch update, reconfigure, file restore and recovery after OTA all end in
`fix_ownership()` (`core/packages/ownership.py`):

- the plugin's files go to the runtime user (`RUNTIME_USER`, `lava` on the U1);
- every `install.data` folder (`$BESPOK3D/var/lib/<name>`) goes to the runtime user, including one an
  older install left as root's;
- every boot script, and every folder from the plugin folder down to it, stays root's with mode 755
  (`core/packages/root_only.py`). Root runs those scripts at every boot, so the runtime user must not
  be able to change one, nor rename it away from a folder it owns.
- the daemon's own records (`manifest.json`, its signature, the saved settings, the wiring record,
  the stock copies and link backups, and the switch-off markers `deactivated.json` and
  `recovery_failure.json`) and the plugin folder itself stay root's
  (`core/packages/daemon_records.py`). Root runs the stored manifest's start commands on reconfigure
  and recovery, writes the stock copies back over the printer's files, and switches back on at
  recovery a plugin whose marker says the safety net took it off, so the runtime user must not
  change or rename any of them.
- a plugin root runs anything from (a service with no `runas` or `root`, a kernel module, an older
  `start` command, a top-level `stop` command, a link into an init.d folder or into a system folder
  such as /etc or /usr, a `system-bin`, `kernel-module` or `web-location` placement in any variant,
  since root runs or reads those: `core/packages/root_runs.py`) stays root's whole, and is taken
  back from the runtime user if an older daemon gave it away. A file the runtime user could change
  there would let it run code as root. Mode 755 keeps every file readable, so Klipper still reads
  the configs such a plugin places. Its data folders are root's too, except a folder that only a
  service running as another user names on its command line: that folder goes to that service's
  own user (`core/packages/data_folders.py`), so the service can write its data and nothing root
  runs reads it. A folder a root service also names stays root's. A link
  target is judged where it lands, with the printer's layout and the plugin's settings filled in; a
  `..` step counts as root's, since a printer link on the way (the DHCP lease folder links into the
  Bespok3d tree) can carry it anywhere. A target that still names no absolute folder, or a folder
  above a system folder, counts as root's, and so does a target in a Bespok3d folder root runs or
  reads (`etc`, `bin`, `sbin`, `lib`, the Python environments, the daemon's code in
  `var/lib/daemon`, `auth`, `run`, `var/db`, `var/active-watch`). A data folder
  named `daemon` is refused, since it is the daemon's own code. If the jinni cannot name the
  printer's variant, the plugin folder is still taken back for root first. Every link the
  printer recorded wiring for the plugin (`wiring.json`) is judged
  too, its own boot script registrations aside, so a link an earlier setting aimed at a system
  folder still counts after a reconfigure. Saved settings that cannot be read keep the plugin root's
  and fail the step.

Reconfigure puts the owners right before it runs the start commands. Every daemon start also runs
the ownership step over every installed plugin (`core/packages/ownership_mend.py`), so a plugin an
older daemon left open is closed at once, not at its next update. A failure there is logged and the
daemon serves on. Before any of that, the printer's start script (`S99bespok3d`, also run as
`S99bespok3d heal` after an OTA recovery) hands the Bespok3d folders root reads or writes back to
root, `run/` and `var/log` included at mode 755, then drops any link found in either. Every
pidfile is removed and then created as a new file that is never a link, so root never writes one
through a link left at its name; the jinni's pidfile is also read without following a link or
waiting on a pipe (`core/jinni_client/pidfile.py`).

The walk never follows a link and refuses a folder swapped for one. A boot script is written as a
new file, never over an existing one, the same way through the older-jinni fallback
(`core/jinni_client/services_sysv.py`). A template is rendered the same way
(`core/packages/templates.py`): it is read only as the plugin's own plain file, and its output is
written as a new file through folders opened without following a link, so a link the runtime user
plants in its own tree can make root neither read nor write a file outside the plugin.

Guarded by `tests/core/packages/test_plugin_ownership.py`, `tests/core/packages/test_root_only.py`,
`tests/core/packages/test_root_runs.py`, `tests/core/packages/test_service_data_folders.py`,
`tests/core/packages/test_packages_templates.py` and `tests/api/test_lifespan.py`.

## A plugin whose manifest cannot be read

A `manifest.json` that is missing, or half written when the power went, no longer traps its plugin on
the printer. Removing it puts every file it patched back to the stock original it kept first (see
`doc/internals/patch-pipeline.md`), and OTA recovery switches that one plugin off, names it in what it
reports back, and recovers every other plugin on the printer as usual.
