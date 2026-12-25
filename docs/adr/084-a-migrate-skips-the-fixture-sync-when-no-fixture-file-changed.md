---
status: authoritative
owner: technical
purpose: ADR-084 — cairn runs bench migrate with Frappe's own --skip-fixtures when no fixture file changed between the two images
---

# ADR-084 — A migrate skips the fixture sync when no fixture file changed

**Proposed:** 2026-11-24 by Jack O'Regan Kenny, as pull request #4, in a larger form. **Reworked:**
2026-12-25 into this smaller form, after Brian's review. **Decided:** 2026-12-25 (Brian accepted
it and settled its five open points, below).

**Adds:** `BR-DEPLOY-028`. **Amends:** `BR-DEPLOY-016` only in its detail: a migrate
still runs after every image enable, but it may leave out one of its steps. **Relates to:**
`ADR-014`, `ADR-022`, `ADR-081`, `ADR-082`.

## Context

`bench migrate` is slow on a heavily customized site. The contributor's site carries a great deal
of fixture data, and a team of four developers merged hotfixes all day, each merge triggering a
converge. Every converge paid for the full migrate, including the many that changed only Python or
JavaScript. Brian confirmed on 2026-12-25 that a migrate is not always necessary for such changes.

The proposal skipped the whole migrate automatically when no schema file's hash changed, and
loaded content with an operator-named method after the swap. Both were set aside: a hash cannot
see the Python that an `after_migrate` hook calls, and running the operator's method is a second
database touch (`ADR-022`).

Frappe 16.20.0's own source (read on 2026-12-25, `frappe/migrate.py`) shows a better seam. A
migrate has these steps: clear the cache; run the `before_migrate` hooks; run patches and sync
the DocType schemas; sync jobs, **fixtures**, dashboards, customizations and languages; run the
`after_migrate` hooks; queue a search-index rebuild. And `bench migrate` already takes
`--skip-fixtures` and `--skip-search-index`. The fixtures step reads only the JSON files in each
app's `fixtures/` folder and imports each with `import_doc`, overwriting what is there. A site
with many fixtures spends its migrate time there, **which has not been measured** (see below).

## Decision

**Run `bench migrate --skip-fixtures` when the database already holds the new image's fixtures.**
`reconcile` lists the new image's fixture files, with a hash for each, and Frappe's version, in
one `docker run` against that image (nothing is added to the image). That listing gives a
fingerprint. After every migrate that succeeds, cairn remembers the fingerprint in
`/run/cairn/fixtures-synced`; it forgets it just before every migrate starts. `reconcile` adds
`--skip-fixtures` to the migrate it already runs only when **all** of these hold:

- the listing was read;
- the image has at least one fixture file;
- its fingerprint is the one remembered, so no fixture file was added, changed or deleted since
  the last migrate finished, and the `frappe` app's version is the same, because the import code
  belongs to Frappe. Brian judged on 2026-12-25 that comparing the version is enough.

In every other case it runs `bench migrate` exactly as today, and says so when the listing could
not be read. Patches, the schema sync, customizations and the `after_migrate` hooks always run,
so the gap that stopped the earlier proposal does not arise: only the step that reads the
unchanged fixture files is left out.

**Why the baseline is the last migrate, not the running image** *(a correction after Brian's
first acceptance: the first version compared the two images, and a review of it found the flaw;
Brian confirmed the new baseline on 2026-12-25).* The running image can hold fixtures the database never received.
Image B's migrate fails before the fixture step, B is running, and image C has B's fixtures: B
and C compare equal, the sync is skipped, and B's fixtures are never imported. A fingerprint that
is cleared before a migrate and written only after one succeeds cannot be wrong that way: a
failed migrate leaves nothing to compare with, so the next pass runs the full migrate. It also
needs one listing, of the new image, instead of two.

**It applies on both strategies,** recreate and hot swap (Brian, 2026-12-25). `BR-DEPLOY-016`
covers both, and the saving is the same. A pass with nothing remembered, such as a first deploy or
the first pass after a reboot, runs the full migrate.

**No operator patterns and no operator method.** Frappe defines which files the fixtures step
reads, so cairn needs nothing from the operator to decide. The only database work is the migrate
cairn already runs, with a flag Frappe supports.

**It says so.** Each time it leaves the fixtures out, it prints a note saying that fixture
files did not change and the fixture sync was skipped. The reconcile result (`ADR-082`) records
it as well. It is a note, not a WARNING: Brian took Claude's recommendation. The skip is safe by
construction, since Frappe defines what the step reads, and a warning on every deploy would
teach operators to ignore warnings. A pass that has no fixture files at all prints nothing,
because there is nothing to skip.

**An escape hatch** (Brian, 2026-12-25). A descriptor key, `[deploy] fixture_sync`, is
`"when-changed"` by default and `"always"` for today's behavior. Brian approved
the key name. The default changes what a deploy does, so an operator can keep the old
behavior.

**The user documentation says what changes.** When fixtures are skipped, a fixture record that
someone edited in the Desk is no longer overwritten by the deploy. That is probably wanted, but
it is a change.

## What it does not do

- **It does not speed up anything but the fixtures step.** A site whose time goes elsewhere
  (patches, the schema sync, customizations) gains nothing.
- **It skips nothing else.** `--skip-search-index` is not used: the rebuild is queued as a
  background job and costs the migrate no time. `--skip-failing` is never used, because it
  ignores failed patches.
- **It cannot see a database restored behind its back.** The fingerprint is cairn's memory of
  what its own migrates did. After a database is restored from a backup, or migrated by hand, it
  may be wrong. A reboot clears it, since `/run` is tmpfs. Until then, set
  `fixture_sync = "always"` for that deploy. The user docs say so.
- **It does not read a changed `frappe` fork's code.** It compares Frappe's version, so a custom
  commit that leaves the version unchanged is missed.
- **No partial migrate beyond this.** Nothing here runs a part of migrate by calling Frappe's
  internals.

## Not measured: the premise

Nobody has timed the phases on the contributor's site. A migrate prints a line for each phase, so
one deploy's journal would show the time between "Syncing fixtures..." and "Syncing
dashboards...". Brian chose on 2026-12-25 to proceed without that figure. `W-055` keeps the
measurement as a follow-up: it will show whether the change saves what is expected. If fixtures
turn out not to be the large part, the earlier idea of an operator-listed skip of the whole
migrate is worth looking at again.

## Considered, not adopted

- **An operator lists the files that never need a migrate, and the whole migrate is skipped**,
  with a WARNING each time and user docs that advise against it. Brian asked for those two things
  on 2026-12-25 when this was the design. It remains possible for changes the fixtures rule cannot
  help, and it carries the risk of silent skipped work.
- **Loading content (print formats, reports) without a migrate,** by an operator's method or by
  Frappe's `import_file_by_path`. It crosses `ADR-022`, and the proposal's own figures put
  content-only changes at about 12% of merges.

## Settled by Brian (2026-12-25)

1. **Both strategies.**
2. **Comparing Frappe's version is enough** to say its import code is unchanged.
3. **A note,** not a WARNING, when the fixtures are skipped (Claude's recommendation, taken).
4. **An escape hatch,** included. Brian approved its name, `fixture_sync`.
5. **Proceed now,** without the measurement.
6. **The new baseline** (what the last successful migrate finished with, not the running
   image), after the review's finding.

*(BR-DEPLOY-016, BR-DEPLOY-025, BR-DEPLOY-026, BR-DEPLOY-028)*
