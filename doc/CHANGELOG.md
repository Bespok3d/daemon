# Changelog

## 0.16.0

A daemon started at enrollment or at the recovery after a firmware update no longer keeps the
printer screen's Moonraker connection open. Before, it could hold that connection until the next
reboot, and after a screen restart Moonraker kept queueing messages for it until it ran out of
memory.

An update that leaves out a config template the printer already holds now works. Before, it
failed with "the template is not a plain file of the plugin" and the installed version was
put back. This hit every plugin with a template, such as Camera HW Accel, the Bambu and
Creality RFID readers, and Spoolman.

A setting left empty because it came empty now takes the default a later version of its plugin
brings. Before, the empty value kept winning over the new default. A setting the user emptied or
typed stays as the user left it. A setting left empty before this version, on a plugin already
updated to a version with a default, cannot be told apart from one the user emptied, so it stays
empty.

When an update fails and the installed version is put back, restarting that version now shows as
its own step, in the app's language, instead of as a second "Restart services" step.

A required setting that has a default now gets that default when nobody sends a value, the same as
the app's install form shows it. Before, an install that sent no value was refused, and a recovery
after a firmware update switched the plugin off. Only a required setting with no default is still
asked for.

A required switch or dropdown with no default now gets the value the app's form starts it at: off
for a switch, the first choice for a dropdown. Before, the app filled it but the printer did not, so
an update that added such a setting, or a recovery, was refused or switched the plugin off.

The printer now fills in a plugin's settings exactly as the app's install form does. A setting with
no default starts empty instead of leaving its name written in the plugin's files. A number such as
2.0 is written as 2, the way the app writes it. A setting marked required in any way the app reads
as required, such as "true" written as text, is now asked for by the printer too. Before, an update
or a recovery could give a plugin different values than the app showed, or let a plugin install
without a setting it needs.

The printer and the app now share one rule for the value a setting starts at, so they can no longer
drift apart. A default that cannot be written into a file, such as a list, now counts as no
default, as in the app, so the setting starts where the app's form starts it.

A plugin with a setting that has no name, or a settings list the printer cannot read, is now refused
at install with a plain message that its maker needs to fix it. Before, the install failed with an
unclear error or went ahead with that setting ignored. Already on the printer, a settings change is
refused the same way, and recovery switches that plugin off and recovers the others, where before it
could stop the whole recovery. No published plugin is affected.

The printer now refuses a plugin when a setting marked required only on its settings form is empty,
a setting locked on the form included: the lock applies after install, so the app asks for it at
install like any other. Before, the printer checked only the plugin's own list of required values,
so such a setting could be left empty and the plugin installed without it. Now the install, update,
settings change and recovery refuse it the same way, and the app names the setting to fill in. A
plugin already installed with such a setting empty is switched off by the next recovery and needs a
reinstall. No published plugin is affected.

A plugin's service can now say which kind of user it runs as, such as the Klipper user, instead of
always running as root. The printer's adapter decides which real user that is. If the printer cannot
run the service as asked, the install is refused before anything is written, and the message says an
adapter update may add it. A service that says nothing still runs as root, as before.

A plugin with a service that runs as root, a kernel module, a start or stop command, a file it
links into a system folder (a udev rule, for example, even through one of its settings), or a
program for the printer's own command path now keeps all its files, and its data folders, owned by
root.
So does a plugin that links into any plugin's folder, its own included: the link takes the place of
a plugin's file, or of its manifest, which names what root starts.
Before, the Klipper user owned them, so anything running as that user could change a program the
printer then ran as root. In every other plugin, the records the daemon keeps about it (its manifest,
its settings, its saved copies of the printer's files) are now root's too, for the same reason.
Plugins already installed are fixed when the daemon starts. Klipper still reads their config files
as before.

A plugin must now ask permission for every kind of file it adds or changes, a service it runs, and a
restart it needs. A plugin that does more than it asks for is refused before anything is written. A
plugin already on the printer is never switched off by this after a firmware update.

Bespok3d's own folders on the printer now belong to root. Printers set up before were giving them
to the Klipper user, so anything running as that user could have made root write a file anywhere or
run a changed script. The printer fixes this by itself at every start and after a firmware update.

A plugin that runs a part as root and another part as the Klipper user now gives that second part's
data folders to the Klipper user, so it can save its data again. A plugin that places a web server
setting or a kernel module now stays root's, like one with a root service, because root reads those
files. The records that say a plugin was switched off are now root's, so nothing else can make the
printer switch a plugin back on. A plugin's config template can no longer make root read or write a
file outside the plugin. A file planted where the daemon keeps its helper's process number can no
longer stop the daemon from starting. A plugin that links into the printer's access list, process
numbers or database folders, or steps up with `..` in a link, now stays root's too.

When the printer refuses a plugin because of where it would put its files, the app now shows the
reason in plain words, like any other refusal, instead of a general error.

Plugins in the older install format are held to their permission list too: linking into Klipper's
config, a plugin service's boot script, a udev rule or a web interface in the printer user's
home folder each needs its permission, and so do starting its own service and restarting a
printer or Bespok3d service. A plugin with an older-format entry no permission covers, such as a patch to
printer files, is refused before anything is written, and so is one whose settings could change
those entries. A plugin already on the printer is never switched off by this.

A plugin whose install list is malformed, such as a broken list of printer-specific
versions of its files or a section that is not a list, is now refused in plain words before anything
is written, instead of failing with an error. Installed together with other plugins, only it and the
plugins that need it are left out.

When the app asks for a plugin's saved settings, the printer now also says which settings the
installed version of that plugin knows. The app uses it to ask only for settings that are really new
in an update.

The check that the daemon still answers in the shape the app expects now reads the one shared
sample from the published contract package, instead of a copy kept in this repo and another in the
app.

A package picked with others whose manifest does not name its plugin, or whose lists of services,
dependencies or conflicts are malformed, is now left out with a message saying it cannot be
installed, and the rest still install. Before, it could stop the whole pick. Two uploads with the
same file name that cannot be read each get their own line in the results.

A setting sent by the app can no longer change a printer path, such as where the printer keeps its
config. The printer's own paths always win.

A plugin may now link its web interface into the printer user's home folder through
`$RUNTIME_USER`, so it installs on printers whose user is not `lava`.

When plugins picked together conflict, the message no longer calls a plugin from the same pick
installed. A plugin that needs several users the printer does not offer is now told so in correct
plural words.

A refusal the app can show (a plugin that does more than it asks permission for, an install list the
printer cannot read, a web interface module the printer cannot host or that has the wrong name, a
user the printer cannot run a service as, a missing service, a conflict, a printer with no managed
services or kernel modules, and a plugin left out or not updated because one it needs did not land)
now carries a code and, where it has them, the names it is about, next to the English sentence, so
the app can say it in the user's language. An app older than this still gets the English sentence
alone, never the code.

The daemon's README and contributing guide now link to the Bespok3d Discord, where Botspok3d
answers questions about the docs.

The daemon's checks now use the same fixed versions of ruff, mypy and pytest as every other Bespok3d
repo, taken from one shared list.

The tests for the daemon's startup script now live with the daemon: it runs from the right folder,
frees its port and starts a fresh log on every start. Before, only the adapter's tests checked this,
so a change to the script was not tested where it was made. Nothing changes on the printer.

A plugin can now add a module to the printer's web interface. It must ask for the ui-module
permission, the module must carry the plugin's own name, and the printer's adapter must say it can
host one. Otherwise the printer refuses the plugin and tells you why.

Two plugins that place a file of the same kind under the same name can no longer both be installed.
The second one is refused before anything is written, and the app names the plugin already holding
that file.
Before, the second one took the first one's file, and removing either plugin removed it for both.

The printer now puts plugin changes on its own files itself, the same way on every machine, and no
longer needs the `patch` program. The patched files stay byte for byte what they were.

The printer now asks its adapter where plugin boot scripts go, so a printer that boots another way
can say so. A printer with an older adapter keeps the boot script paths it always had.

Removing Bespok3d can now take its settings and data with it, when you choose to: the printer then
removes the whole Bespok3d config folder, plugin data and your own config files there included,
after every plugin is gone. Without that choice nothing changes, and they stay. A printer whose
jinni is too old to remove them says so before anything is removed, so it is never left half torn
down.

The note at the top of the packaging script no longer points to a second file list that does not
exist: the printer gets whatever the package holds. Nothing changes on the printer.

When the printer refuses a plugin in a batch of installs or updates because a setting has no value,
it now tells the app which settings in a fixed form, the same way it does for a single install. The
app no longer has to read the printer's English sentence to ask you for them. The daemon and the
app take that form from the one shared Bespok3d library, so the two cannot drift apart.

The printer's Bespok3d service no longer starts without its security certificate. Before, it
started without encryption, which the app never accepted anyway. Setting the printer up again from
the app makes a new certificate.

A plugin update that is refused, or fails while unpacking, no longer deletes the plugin you had. The
new version is now checked on the side first, and only takes the old one's place once nothing
refuses it. Until then the old version, its settings and its data stay exactly as they were.

Updating a plugin now removes what the new version no longer ships: links into your printer's
config, old files, startup scripts and their autostart links. A printer file a dropped link had
covered comes back as it was. Switching a plugin off or removing it now also removes every link
the printer recorded for it, not only the ones its manifest still lists.

A plugin's data folders now belong to the user the plugin runs as, so its service can write its
own data. Folders an older install left behind are fixed too.

A plugin update that fails after the new version is in place now puts the old version back, working,
with its settings, its links and its services, which start again at once. Before, the old version
was gone and the new one was switched off. This holds for an update in a batch too.

If an update fails while it stops the old version or swaps the new one in, the old version now
starts again at once, not at the next boot.

An update cut off by a crash or a power loss is now put right when the printer's Bespok3d service
starts, not at that plugin's next install. If a print is running then, it is put right at the next
start. Until then that plugin cannot be installed, removed or have its settings changed.
Nor can a plugin it needs be removed, even when the cut-off plugin is only in its update folders.

Removing a plugin together with what needs it no longer crashes when two plugins need each other.

When several plugins are removed together and one of them goes with a plugin it needs, it is now
reported as removed, not as "not installed".

When several plugins are removed together and one of them is not installed, the result now lists it as
"not installed" instead of leaving it out.

A plugin's startup scripts now belong to root, and the plugin itself can no longer change them, so
it cannot change what the printer runs at boot. This holds after every install, update, settings
change, file restore and recovery after a firmware update.

When you remove a plugin you can now ask for its data to be erased too, such as an account link or
saved settings. Only the data that plugin keeps for itself goes: data another plugin also uses
stays, and so does the data of plugins removed along with it. Without the option the data stays,
so a reinstall picks up where it left off.

A plugin's data can now be downloaded as one archive, for a backup before it is erased.

## 0.15.0

The printer now tells the app the fingerprint of each installed plugin's package, so a plugin
rebuilt at the same version can be offered as an update. Plugins packed before fingerprints existed
are simply not listed.

The printer now also tells the app the fingerprint of the daemon and the jinni it runs, so a daemon
or a jinni rebuilt at the same version can be offered as an update too. A printer set up before
this change reports none until the app next installs or updates them.

A plugin update that adds a new setting now installs and recovers with that setting's default.
Before, the camera plugin failed with "no value supplied for CAMERA_FREEZE_RECOVERY" when the app
or the saved settings did not know the new setting yet.

The printer now watches its kernel log and tells the app when its screen is stuck. You can choose
to have it reboot itself instead, when it is not printing. After such a restart the app tells you
why, even if it was closed at the time. It needs the printer's adapter at version 0.2.0 or later.

A plugin that changes one of the printer's own files now still installs after a firmware update
adds a line at the start or the end of that file. Before, the printer refused it, even though the
plugin's change still fitted the file.

The printer now looks for its certificate inside its own Bespok3d folder, wherever that folder was
put, so a printer that does not keep Bespok3d where a Snapmaker U1 keeps it still answers the app
over an encrypted connection. Before, the daemon looked in the one place a Snapmaker uses, found
nothing on any other printer, and fell back to an unencrypted connection the app then refused. This
is what lets the Klipper on Linux adapter enrol a Voron 2.4 or any other Klipper printer whose host
is a Linux box, where Bespok3d lives in the printer user's own home folder.

Nothing changes on a Snapmaker U1: the folder it has always used is the folder the daemon now asks
for.

The app can now ask the printer to try a web address, such as the address of a Spoolman server.
The answer says whether the address works from the printer, which is where the plugin will use it.

Access tokens no longer end up in the printer's log. Tokens an older version wrote there are wiped
when the printer starts.

A printer that only lost its Bespok3d setup lines is now put right without installing every plugin
again, so the repair is much quicker. If anything else is wrong, this quick repair is not used.

Recovery no longer restarts the printer's services one by one when a reboot comes right after, which
made it slow. The report says the reboot took care of them.

The app now hears how each plugin's install turn ended, so a plugin that was skipped or switched
off is never shown as done in the install list.

When a plugin needs another plugin that is switched off, the printer now switches it off at once,
together with every plugin that needed it in turn. Before, Klipper stopped on one of them at a
time, so the printer restarted once for each: ten restarts and almost ten minutes on a printer
with eight RFID readers, longer than the app waits. Now it takes one restart.
It is also done before any restart, and recovery after a firmware update no longer puts such a
plugin back.

A change that ends in a printer reboot can now get the same check after the reboot that a restart
gets, so a plugin that stops Klipper from starting is switched off then too. The app asks for this
check from 0.7.7 on.

The printer's log now says which plugin the safety net blamed and why, so a problem can be
followed after the fact.

After a firmware update, a plugin that needs another plugin that did not come back is now switched
off, the same as a plugin that failed itself. Before, it stayed in the printer's settings
and the printer stopped with an error every time it started. Its files are kept, the reason names
what it was missing, and you can install it again once the plugin it needs works.

After a firmware update, switching off or removing a plugin that changes printer files no longer
puts back files from the old firmware. This covers a plugin you switch off or remove, one the
printer switches off because it failed or because something it needs did not come back, and a
plugin you had switched off before the update. The plugin's own change comes off the file, and the
new firmware's lines, your own edits and other plugins' changes stay. When the printer cannot be
checked, the saved copies are thrown away and the printer's file is left as it is; recovery does the
same for a plugin whose files are damaged. Reinstalling the plugin fixes it.

After a firmware update, a plugin that takes over a printer file another plugin already changes now
keeps the new firmware's file as its original. Before, it could take the old firmware's copy the
other plugin had saved, so its install failed or put an old firmware file back on the printer.

When two plugins give the same feature and one of them fails after a firmware update, a plugin that
needs that feature now waits for the other one. Before, it could be switched off while the other one
was still on its way.

After a firmware update, recovery now turns back on a plugin the printer switched off because the
update had wiped files it uses, together with the plugins switched off along with it. Before, it
stayed off and a working plugin was silently lost. Only a plugin that still fails stays off, also
at the next recovery. A plugin you switched off yourself stays off, and so do the plugins you
switched off together with it.

When Klipper stopped on a plugin's config section written in capitals, such as `[AFC]`, the printer
did not find which plugin it came from, because Klipper names it in small letters. It now finds it
either way and switches that plugin off, so the printer starts again.

An optional setting left blank now installs. Before, the printer refused the whole install because
an empty value did not pass the allowed-characters check, even when the plugin said the setting
could stay empty. Whether a blank is allowed is now the plugin's call, and a required setting left
blank is still refused.

An update can now leave out files the printer already has exactly as the plugin ships them, so
updating a plugin with large files sends much less. If a file left out is missing on the printer
or is not the same, the printer refuses the whole update before it changes anything, and the
reason says which files. When several plugins update together, only that plugin's update is
refused.

The app can now ask the printer which of a plugin's files changed since it was installed, and put
back just those files. Only the plugin's own files can be put back, and only exactly as the plugin
shipped them; anything else is refused before a file is written. This is refused during a print,
or when the printer has too little free space.

A package with a file name that contains `..` is now refused. The printer wrote such a file
somewhere else than where it checked it.

A plugin that runs in its own Python setup now gets that setup repaired when it was damaged, for
example by a power cut during an install. This happens on the next install, update or recovery.
Before, the damaged part was kept, because it looked already installed. Only the damaged parts are
installed again.

## 0.14.0

Plugins that used to change Snapmaker's own program files now hand those files over to the base
layer, and the printer does the whole move while it installs and updates the way it always does.
There is no migration step to run. Whichever arrives first, the base layer or the plugin's own
update, the printer ends up in the same place.

A plugin that stops changing one of Snapmaker's files puts the printer's own file back before it
lets go of its copy of it. If the printer refuses that write, the copy is kept, so the file can
still be put back on the next try.

A file whose original the printer cannot establish stops that plugin's install before a single
change is made to the file, and the printer keeps running what it was running.

A printer that loses power partway through one of these changes is left with a whole file, never a
blank or half written one, and still holds a copy of the original to finish from.

The printer now checks a change the same way it applies it. Before, a package could be turned away
on a printer whose files it actually fitted.

After a firmware update the printer takes the file it is running now as the original. Before, it
took the copy an installed plugin had kept from before the update, and changed a file the printer
no longer runs.

A recovery that finds a file whose saved original has gone missing takes a fresh copy of the stock
file and puts the file back, so a printer holding no original is not a printer with no way back.

A plugin whose `manifest.json` was left half written, by a power cut or a failed write, no longer
stops the next install, the next update or a recovery. The plugins next to it go through, and the
answer names the plugin that could not be read instead of passing over it in silence.

A plugin taking one of these files over stops when a plugin next to it cannot be read, and says
which one. That plugin may be the one holding the file's true original, and taking the live file
instead would bake somebody else's changes into the printer's original for good.

A plugin whose manifest is gone or torn comes off the printer with every file it changed put back
to stock, instead of staying changed for good.

An update refused after the printer had already unpacked it keeps the working install's stock
originals, so that plugin can still be put back to stock later.

A recovery that meets one torn manifest switches that one plugin off and names it. Every other
plugin still comes back.

A collection can now hold another collection, so a plugin that has become a set of smaller plugins
installs in one go.

A stock copy that an older daemon saved under the bare file name is left alone when there is no
manifest, rather than written to a guessed path over a file the plugin never touched.


## 0.13.1

Switching a plugin off is now refused when another installed plugin needs it, and the answer names
the plugins that need it. Before, it switched off and the plugins that depend on it were left
broken with nothing said. When the printer switches a plugin off by itself to stay usable, it now
names every plugin that went off with it, instead of only the one that failed.

Updating several plugins at once now runs the same checks installing runs. An update that needs a
plugin this printer does not have, or that clashes with one it does have, is refused before a single
file is written.

A package now says which daemon it needs, and the printer checks that itself rather than trusting
the app to have checked. A package built for a newer daemon used to install and then quietly do
nothing; it is refused, and the answer says which version the package wants and which one this
printer runs.

A package too big to unpack on this printer is refused before unpacking starts, so a large plugin
can no longer fill the printer's storage part way through installing.

A package with a file that unpacks to more than it says it does is refused, and nothing it started
writing is left on the printer. Before, unpacking stopped part way through and the half-written
plugin stayed on the printer, so it was listed as installed when it never was.

Uninstalling a plugin that had patched two files of the same name in different folders now puts both
originals back where they belong. Before, the second file overwrote the first one's saved copy, so
uninstall could put the wrong file back.

A plugin that says it brings its own Python libraries but does not actually carry them is refused,
and it is removed from the printer instead of being left behind half installed.

A plugin restart no longer stops the printer's safety net. When a service was restarted and the
printer did not report back on it, the check that switches a bad plugin off failed instead of
running, which left the plugin in place and the printer with no safety net.

## 0.12.25

A plugin with a numeric setting or an on/off switch now installs. It stopped with "expected string or
bytes-like object, got 'int'", which named no setting, so there was nothing the user could act on and
nothing telling the plugin's author what to change. A setting the printer cannot use is still refused,
by name, as before.

## 0.12.24

Putting the plugins back after a firmware update no longer switches off a plugin whose files another
plugin had edited on the printer. A plugin that writes into another one's web interface leaves that
file different from what the package it came in recorded, and that was read as a broken plugin and
switched off. The plugin is now put back and left running, and the files that differ are reported, so
the app can offer to install it fresh instead of the user finding it gone. Installing and updating
still refuse a package whose files do not match what was signed: there the difference means the
package itself is wrong.

Putting the plugins back also says where it is now. It reports its list and each plugin as it
finishes on the same feed an install reports on, so the wait shows plugins going past instead of
nothing.

The daemon's start-up script checks that a process really is the daemon before it signals it. The
file holding the daemon's process number survives a reboot, and after one that number belongs to
whatever the printer started next.

The daemon and the jinni have to be a matched pair, and the daemon now checks before it installs or
changes a plugin rather than finding out afterwards. It refuses with which of the two is too old, the
version it needs and the version it found, so the app can say what to update instead of just saying
no. A version it cannot read is not treated as too old.

When a plugin stops the printer coming back up, the daemon switches plugins off until it does. It
could switch off itself or the jinni in the process, which left the printer running but no longer
reachable by Bespok3d, and nothing on the printer able to put the daemon back. Both are now left
alone.

A daemon is published by a `daemon-v*` tag now, and by nothing else. Until now any push to main that
touched the daemon source built a package and registered it in the org index, which offered every
enrolled printer a daemon built from whatever main happened to hold at that moment, work in progress
included. Tagging is the maintainer saying which tree is the release, and it matches how the jinni
already releases.

The run is refused before the build if the number in the tag and `DAEMON_VERSION` disagree, so a tag
can never publish a package stamped with a different number.

## 0.12.23

The daemon's Python dependencies now travel inside the package. They are downloaded as aarch64 wheels
when the package is built and packed into it, so installing the daemon on a printer needs no network
beyond the app that is already talking to it. Until now the package carried no wheels and the printer
fetched them from pypi.org at enrollment, which failed on any printer whose network only opens SSH.

The one dependency this repo used to carry by hand, pgpy, is gone. No daemon code has imported it for
some time; the wheel and the two doc lines calling it a shipped runtime dependency went with it.

`requirements.txt` now also names pydantic and starlette, which the daemon imports directly and had
been getting only as dependencies of fastapi.

The release workflow now carries the step that registers the daemon in the org index, so no one has to
remember it by hand. It runs on a push to main, the same trigger every plugin repo registers on: the
daemon is plugin zero here too.

## 0.12.22

The self-check was split into a package of its own and package repair was added.

There is no 0.12.21. The version went from 0.12.20 straight to 0.12.22, and no tree was ever released
as 0.12.21.

## 0.12.20

The `-dev` suffix is gone from the version number. Every release up to `0.12.19-dev` carried it,
including the published ones, which said "unreleased" about software that was on printers. From
here the daemon is plain semantic versioning and nothing else. No behaviour changed with this
number; the entries below keep the suffix because that is what those releases were called.

Anything declaring a `min_daemon_version` lost the suffix at the same time, so a constraint that
read `0.10.1-dev` now reads `0.10.1`. No printer changes behaviour because of it: the app reads only
the numeric release when it compares a daemon against a constraint and ignores everything after the
dash, so a printer still running a `-dev` daemon satisfies exactly what it satisfied before.

## 0.12.18-dev

Out-of-memory detection for the constrained-board safety net. A new
read-only `GET /oom` reports whether the kernel's OOM killer has fired, its most recent victim, and
the cumulative kill count a client dedupes on. The jinni reads /proc/vmstat and the kernel ring
buffer; the daemon relays a machine token (`oom-kill`) the app localizes plus the victim
line. Detection only: the daemon prevents no OOM here. Whether the victim was a core print service or
a plugin is NOT classified (the victim comm is `python3` for the python services, so a comm match
cannot tell them apart; that verdict is a follow-up for when real hardware exists). Preventing OOM
(an oom_score floor, a print-versus-plugin coexistence policy) is deferred until the real 512MB board
and firmware exist to measure against. Device-unverified (no 512MB
hardware yet); logic is unit-tested on both sides.

## 0.12.17-dev

Install-time `require` enforcement. Installing a plugin whose `require`d
service is provided by no installed, non-deactivated plugin is now refused up front with a clear
`RequirementError` (mapped to a 409 the app localizes), instead of half-applying and failing later.
The check runs on both the single install and the batched "install selected"; in a batch a sibling
package can satisfy the requirement (providers are applied before their dependents), mirroring the
existing conflict gate. OTA recover's own precondition skip is unchanged. Every shipping plugin
declares `require: []`, so the gate is inert for them and fires only for the VPN plugins that need
`tun`.

## 0.12.16-dev

The kernel-module OTA autofixer. After a firmware update bumps the
kernel, a plugin's `.ko` no longer matches, and the daemon now names that failure precisely instead
of a generic "install phase failed", so a stale module deactivates cleanly and the printer keeps
working.

- **`kernel` capability fact + `vermagic` variant dimension.** The jinni reports the running kernel's
  release and version magic (the `kernel` fact, read from a loaded module via `modinfo`: the ground
  truth a `.ko` is built against, richer than `uname -r`), and `vermagic` joins the variant
  dimensions in `conditions.py` as the finer key for a module whose ABI differs between two kernels
  that share a release. Full contract dance: the `KernelInfo` schema, the TS wire mirror, the
  regenerated contract fixture, and the fakes.
- **Load-failure classifier + `kernel_module_failure` fixer.** When a kernel-module load
  fails, the jinni classifies it from the kernel ring buffer and emits a
  `kernel-module:vermagic-mismatch` token; the daemon relays it through the safety net's one
  attribution brain (a new `kernel_module_failure` fixer) so the plugin deactivates with that token
  as its reason and its dependents skip, exactly as the OTA recover path already deactivated a broken
  plugin. The classifier keys on the kernel's actual version-magic verdict, never a bare non-zero
  load (a module that loads then misbehaves is a different cause, and a vermagic verdict is the honest
  limit of what a load check can prove); classification is best-effort, so a dead-jinni round-trip degrades to the generic reason
  rather than aborting the install.

## 0.12.15-dev

The kernel-module mechanism gets its first real specimen (the `tun-module` plugin), and two guards
the specimen exposed.

- **`kernel_release` variant dimension.** A `.ko` is cross-built per kernel, so a `kernel-module`
  place entry now selects on `when.kernel_release` (the running kernel's `uname -r`, an exact-match
  dimension in `conditions.py`). The jinni reports it via a new `kernel_release` fact (base tier
  `unknown`; the U1 reads `uname -r`), kept in `variant_facts` only, not the capabilities report
  (the richer `kernel`/`vermagic` capability comes later). A box whose kernel matches no
  variant places no module, which fails closed.
- **`install.kmodule` must load a placed `.ko`.** `normalize_install` now refuses a manifest whose
  `install.kmodule.module` names no `kernel-module` place entry: the loader insmods only from
  `$BESPOK3D/lib/modules/`, so an unplaced module would fail insmod (a safe deactivate). The name is
  variant-stable, so the check holds regardless of which kernel a printer resolves.

## 0.12.14-dev

Kernel modules become a first-class plugin artifact (the mechanism). A plugin can now
place a cross-built `.ko` and have the daemon load it, so a driver like `tun` (for the VPN plugins)
ships the way any other file does.

- **`kernel-module` destination class** places a `.ko` under `$BESPOK3D/lib/modules/`, and a new
  **`install.kmodule`** section declares the module, its device nodes (`/dev/net/tun c 10 200`), and
  whether to load it now. The daemon asks the jinni to render an s05 loader script (it owns
  insmod/mknod/rmmod) and wires it into the autostart dir BEFORE the s65 services, so a
  service that needs the module finds it already loaded. The whole feature is gated on a new
  `kernel-modules` capability flag; the U1 advertises it.
- The module load runs immediately in its own install phase, not through the deferred core-service
  restart batch: a kernel-module load restarts no core service and must precede any service that
  needs it. A load that fails deactivates the plugin, so the printer is never left half-loaded.
- New jinni verbs: `render_module_script` (the loader) and `device_node_present` (a cheap read that
  checks a loaded module's outcome, e.g. `/dev/net/tun`). New `core/packages/kmodules.py`; the
  init-script write mechanic is shared with managed services in `core/packages/init_scripts.py`.

## 0.12.13-dev

The variant engine: a manifest place/instrument entry may carry `variants: [{ when, src|diff }]`, and
the daemon picks the one that fits this printer. `core/conditions.py` matches a `when` over the device
facts (`adapter`, `fw_min`/`fw_max`, `arch`, `board_class`); an unknown dimension fails closed and no
matching variant drops the entry. New `variant_facts()` read verb feeds the pre-pass; capabilities
gain `arch` and `board_class` (the U1 reports `aarch64` and a memory-derived board class).

## 0.12.12-dev

The printer now has a stable identity, and a plugin's applied config is readable. Two additions for
the app's printer-scoped plugin config work (alpha.31):

- **Printer uuid.** At startup the daemon mints a uuid4 once and persists it at
  `etc/daemon/printer_uuid` under the data root (survives OTA, never regenerated while a value
  exists); `GET /status` now reports it as `printer_uuid` (null until a data root exists, so an old
  record or a dev run degrades honestly). Every computer can key its per-printer state to the same
  printer instead of its own app-local record id. New `core/printer_identity.py`.
- **`GET /plugins/{plugin_id}/config`** returns `{"vars": {...}}`, the user variables persisted next
  to the plugin at install/reconfigure time (empty for a var-less plugin, 404 for an unknown one).
  This is the app's tier-1 truth source for the installed Config tab, replacing its global-map
  re-derivation. Token-authed like every route.

Housekeeping: the env-overridable data root (`BESPOK3D_DATA_ROOT`) was declared in four places; it
is now the single `core/data_root.py` (`api/routes/paths.py` retired into it).

## 0.12.11-dev

Batch install and update were separated from the single-package path into their own modules: the batch
route moved to `api/routes/batch.py` and its orchestration to `core/packages/batch.py` +
`core/packages/installer_batch.py`, out of the packages route and the updater. A batch applies every
package first and defers the service restarts to a single restart at the end, the same restart-storm
protection a single install gets. This is the path the app's Collections "Install all" and "Update all"
ride, so a whole set of plugins lands with one Klipper/Moonraker bounce instead of one per plugin.

## 0.12.7-dev

Multiple patch fragments targeting the same file now apply CUMULATIVELY. The daemon's patch flow
fetched the stock file once as a pristine baseline, then applied EACH fragment independently against
that baseline and wrote it back, so a plugin shipping several fragments for one file (klipper-motion
patches `toolhead.py` four times, `resonance_tester.py` three) had every fragment past the first
applied to the unpatched original: a fragment whose context is an earlier fragment's addition failed
(only the single-fragment `shaper_calibrate.py` succeeded). The old in-place model patched the device
file directly, so fragments accumulated; the fetch-and-write-back rework lost that. Now
`core/packages/patches.py` groups fragments by target file and applies them in order to ONE working
copy of the baseline (`_patch_target`), so a later fragment builds on the earlier one, and writes the
cumulative result back once. Each fragment stays its own phase item, named for its diff, so a conflict
pins the exact fragment to re-author (the snap diff tool works at that granularity). The pristine
baseline is still kept once for restore, deduped across a file's fragments.

## 0.12.6-dev

A failed required install phase no longer passes as a clean install. Before, a patch whose hunks did
not apply logged the phase as failed but still returned the plugin as installed-and-working, with its
core effect silently missing. Now install settles its outcome by the phase log (`finalize_install_outcome`,
`core/packages/deactivation.py`): a clean run clears stale markers as before; a failed required phase
deactivates the half-applied plugin (drop its symlinks, restore any patched source, write
`deactivated.json`), the same protection recover gives a broken plugin, so the app shows it disabled,
not installed. The install log is retained for inspection (every phase is still returned and the plugin
dir stays on disk), and the install response `ok` now reflects the real phase outcome instead of a
hardcoded success. The restart safety net still owns a plugin it already deactivated; the marker check
leaves its diagnosis reason untouched.

## 0.12.1-dev

Daemon orchestrates, jinni actuates. The jinni is now a separate process the daemon parents
over a Unix socket, not an in-process class the daemon subclasses. Generic `core/` reaches it through
one seam (`core/jinni_client/`) plus the leaf contract shapes (`jinni.contracts`), enforced by
`scripts/generic_daemon_guard.py`; the retired `as_klipper_printer`, `ServiceActionVocabulary`, and the
`permissions()` snapshot are gone.

- **Print safety is blocked-action TOKENS.** The jinni owns the vocabulary (`RESTART_KLIPPER` /
  `RESTART_MOONRAKER` / `RESTART_DISPLAY`): `blocked_actions()` is the live set, `classify_commands()`
  tags each command. The print guard (`core/packages/print_guard.py`) is pure set membership and raises
  `BlockedActionError`, rendered as `409 {"error":"blocked","blocked_actions":[...]}`; the app localizes
  each token. `/ws/print-state` is a dumb relay over the streaming `subscribe-blocked-actions` verb.
- **Safety-net diagnosis is a token too.** `DeviceHealth.diagnosis` carries a machine token for a
  non-plugin cause (the U1's stock broker down, say); the daemon relays it, the app localizes it.
- **Separation-of-concerns splits.** The jinni is faceted one room per concern (layout / realization /
  facts / probing / health, plus protocol / service / printer_comms for the process and wire); the
  adapter's client and jinni were split by concern and the adapter gained its own gate.

DEVICE-VERIFIED on the U1 2026-06-16: the new daemon+jinni boundary drives plugin install and reinstall
on real hardware. That split is not fully realized yet. The daemon repo still ships the generic Klipper jinni
(`KlipperPrinterJinni` + the klipper facets + klippy/moonraker comms) and `core/safety` still names
Klipper/Moonraker; that is device knowledge, and the daemon's realm is the bespok3d filesystem only, so it
must move to a shared adapter-layer `klipper-jinni` library that device jinnis extend. Also remaining: the
mid-print blocked-action flip on a live print, the jinni RSS footprint measurement, and the escape
hatch (boot-gated inert mode plus declarative wiring-record replay), which is decided but not yet
built.

## 0.11.8-dev

First release cut from the standalone daemon repository, extracted from the Bespok3d monorepo
("b3 zero"). The daemon is now packaged as a publishable `.b3` and carries its own gate
(`scripts/check.sh`: ruff + mypy + pytest on Python 3.11), packer (`scripts/pack.sh`), and release CI.

No runtime behavior change versus the monorepo's `0.11.8-dev`. The only code change in the extraction
was making the daemon's strict mypy gate genuinely pass: 19 pre-existing type errors that the monorepo
gate had hidden (it ran mypy without the daemon's config) are now fixed, all type-only or runtime
no-ops (the full test suite is unchanged at 265 passed / 5 skipped).
