# Documentation Changelog

Per the Scribe Coding working agreement (`/CLAUDE.md`), this file records revisions to
the project's **living documentation** — requirements, decisions, and design records —
so conflicts can be reconciled against the docs rather than by interrupting the user.

Newest entries first. Dates are absolute. This tracks *documentation* changes; source
code changes live in git history.

---

## 2026-12-24 (every converge ends with a reconcile record, `ADR-082`, `BR-DEPLOY-026`)

Proposed by Jack O'Regan Kenny in PR #2 (2026-11-24) and accepted by Brian. A converging
`reconcile` pass ends with one `reconcile record` JSON line on stdout: strategy, whether `bench migrate`
ran and which tables Frappe touched, seconds per step, and, with `[record] probe_url` set, a summary of
what that URL answered during the pass. It observes only. Brian ruled out a shared prefix for
machine-readable lines, renamed the marker from the proposal's `deploy record` to `reconcile record`
(the user documentation reserves "deploy" for ordinary English), and deferred the question of
sending the record to the failure webhook until that webhook exists.

- Reimplemented against `version-16`, not merged from #2, which sits on fork changes that are not
  here. `reconcile_record.py` and its tests are Jack's, committed under his name; the integration is
  new. Client names and the fork's migrate-skip context are removed from the records.
- **Claude's addition, awaiting Brian's confirmation:** `BR-DEPLOY-026` says a failure's log text
  MUST NOT enter the record, so the `W-051` log tail cannot reach it. The code already takes only
  the first line of the error.
- `userdocs/reference/target-descriptor.md` gains a `[record]` section, Jack's text. **Claude's
  addition, awaiting Brian's confirmation:** it is narrowed to say that only `reconcile` prints a
  record, because `start` and `restart` converge without one. Whether they should is a new open
  decision in `OPEN_DECISIONS.md`.
- Names settled before release, at Brian's request after a review of confusing terms: the record
  says `strategy` (as the descriptor does) instead of `path`, `tables_touched` instead of
  `tables_written` (Frappe's own word is "touched", and its list can include name fragments such as
  `tabHas`), and the steps `start_new` and `stop_old` instead of `web` and `retire` (`cairn-build
  retire` means something else). The settings class is `RecordSettings`, since `Record` is the data
  of one pass. The `[record]` keys `probe_url` and `probe_interval_ms` stay.
- Two fixes to `reconcile_record.py`, found in review and committed separately from Jack's file: a
  probe request that raises (a cut-off response during a proxy reload) now counts as a failed
  sample instead of ending the probe thread, and the probe always takes one sample. A pass
  with no printer starts no probe.
- `W-045` records the live check. Not run on a real target.

---

## 2026-12-24 (a hot swap removes old containers with their volumes and keeps a failed candidate's log, `BR-DEPLOY-025`, `ADR-081`, `W-051`)

Two changes to how a hot swap removes containers, made together because they touch the same
lines.

- **Volumes.** Proposed by Jack O'Regan Kenny in PR #5, whose commit sat on top of fork changes
  not in `version-16` and could not be cherry-picked, so it is reimplemented here with his
  idea and credit. The image declares `logs` as a volume, so every container gets an
  anonymous one, and a plain `docker rm` left it behind: one per container, per deploy. Retired
  web containers and failed candidates are now removed with `docker rm -v`, which removes only
  anonymous volumes. `ADR-081` records the dependency: `sites` survives only because the
  compose file mounts it. Volumes already left on a target are not removed;
  `docker volume prune` (Docker 23 and later) clears them once.
- **Candidate log (`W-051`).** Before a failed candidate is removed, its last 100 log lines are
  read and appended to the failure report on stderr, for every candidate started, not only
  the one that failed. The failure webhook never carries them (`BR-DEPLOY-020`); no webhook
  code exists yet, and when it does it must not take the exception's text as its summary.

The report also names any candidate that could not be removed, and cuts a log line at 500
characters (Claude's addition, awaiting Brian's confirmation).

PR #5 stays open until this lands, then closes with thanks. Tested against the fake compose
project; not run on a real target (`W-044`).

---

## 2026-12-24 (working layer moved to a private repository)

At Brian's direction, cairn now has a separate private repository, checked out as `internal/`
and gitignored here, for the working layer: `status.md`, five working plans and the three
`docs/scratch/` notes (including the review of a downstream fork's changes). Requirements, ADRs,
decisions, `docs/open/`, the lessons files and user docs stay public, as do `docs/discussions/`
and `04h-lessons-frappe-asset-caching.md`, which Brian has not yet ruled on. `AGENTS.md` now
states the placement test and the rule that nothing public depends on `internal/`; the
"Unfinished work" section became a pointer to `internal/status.md`. The pattern follows
`erp-sandbox`. Process, so no decision record. The moved files remain in this branch's earlier
commits, which were already pushed.

---

## 2026-12-24 (CI workflow added, PR #7)

`.github/workflows/tests.yml`, the repository's first code CI, is in PR #7 (branch
`ci/test-workflow`, not part of this branch): `ruff check src` and `pytest` on Python 3.11 and 3.13
from `uv.lock`, `ai/tools/docs_check.py`, and a package job (build, `twine check --strict`, wheel
smoke test; no upload, no credentials). Its first run found that Typer forces colored output when
`GITHUB_ACTIONS` is set, breaking three option-name tests; the job now sets
`_TYPER_FORCE_DISABLE_TERMINAL`. PR #7 also carries `d086658` (the `docs/scratch` exemption above),
which merges cleanly with this branch. Process tooling, so no decision record.

---

## 2026-12-24 (`ADR-076` reaffirmed; a `main` branch was considered and rejected)

Brian asked whether `main` should be the primary branch. A draft superseding record was written,
then **rejected by Brian and deleted** (never merged or indexed) after he raised the decisive
objection: users tracking `main` would silently receive a v17 tool when `main` moved to v17. His
scenario is now recorded in `ADR-076` as evidence. `ADR-076` stands unchanged. The remote `main`
branch was already gone (verified 2026-12-24); only a stale local tracking ref remained, now
pruned. Brian closed the version-bump question (commit it alone). Whether
cairn's own version should follow the Frappe major was parked by Brian as low priority: `OQ-009`.

---

## 2026-12-24 (five workstream plans written)

Five plans in `docs/plans/`, one per topic, so a fresh session can resume one without this
session's context: `pr-triage-and-credit.md`, `hot-swap-follow-through.md`,
`asset-caching-and-proxy-decisions.md`, `app-subfolder-pr6.md`,
`housekeeping-and-release-hygiene.md`. Each separates what Brian settled from Claude's
unconfirmed recommendations. Routed from the `AGENTS.md` unfinished-work section and
`ai/CURRENT_CONTEXT.md`. No decisions were made by writing them.

---

## 2026-12-24 (`docs/scratch/` exempt from the word limit and link checks)

Methodology change at Brian's request. `ai/tools/docs_check.py` now skips `docs/scratch/` for
`DOC001`, `DOC002` and `DOC005`; `tests/test_docs_check.py` covers it and
`docs/technical/01-documentation-conventions.md` says so. Reason: the 2200-word default applied
to working notes, and fitting the `W-048` review under it cost detail. This also stops the
long-standing broken-link errors in `docs/scratch/workflow.md`. Not changed: the status header,
the promote-or-delete rule, or the foundation project's `tools/docs_check.py`, which is a
separately derived tool.

---

## 2026-12-24 (`W-051` details settled)

Brian set the `W-051` log tail at the last 100 lines (Claude had suggested 50) and agreed the
rest: every started candidate, stderr and journal only. The sentence in `ADR-081` saying the
failure webhook may carry the logs was struck (payload has no logs; they could leak secrets to
an outside URL). Implementation waits until Brian has reviewed PR #5.

---

## 2026-12-24 (`ADR-081` accepted)

Brian accepted the opt-in hot swap. `ADR-081` is now `authoritative` with a "Decided" line;
`BR-DEPLOY-025`'s marker, the ADR README row and the implementation index row no longer say
"awaiting Brian". `OPEN_DECISIONS.md` row is `implemented` (code merged upstream, not verified
live). `W-048` is unblocked (`open`); its review is still not agreed. `AGENTS.md` now lists
`W-051` and `W-044` as the remaining hot-swap work. The entry below recorded the open-point
answers while `ADR-081` was still `exploratory`.

---

## 2026-12-24 (`ADR-081` open points 2 and 3 answered)

Brian confirmed two recommendations Claude made (the reasoning is in `ADR-081`, "Decisions
recorded 2026-12-24"). `ADR-081` stays `exploratory`: Brian has not yet said he accepts the
hot swap itself.

- **Point 2, the 30 second stop grace:** stays a constant (`STOP_GRACE_SECONDS`); no descriptor
  key. If a need appears, prefer reading the compose file's `stop_grace_period`. `W-048` item 4
  (per-service graces) is to be ruled on in the same pass; not accepted by this answer.
- **Point 3, a candidate that never answers:** still removed (consistent with "never roll
  back"), but its logs are captured first and included in the failure report. `BR-DEPLOY-025`
  gains that clause; implementation is the new **`W-051`** (open, no code yet).
- `OPEN_DECISIONS.md`, `OPEN_WORK.md` (`W-048` note, `W-051`) and `AGENTS.md` updated.

---

## 2026-12-24 (ADR renumbering to avoid a collision with open pull requests)

Open pull requests #2 to #5 on `version-16` (a downstream team's branches, none merged) use
`ADR-082`, `ADR-083` and `ADR-084` for the reconcile record, the retry back-off and the
migrate-only-what-changed decisions. This branch had already used `ADR-082` and `ADR-083`.
Brian chose to move this branch's two ADRs rather than ask the PR author to renumber.

- `ADR-082` (asset cache policy) is now **`ADR-085`**; `ADR-083` (how traffic reaches the
  frontend) is now **`ADR-086`**. Files renamed with `git mv`; every reference updated in
  `AGENTS.md`, this file, `04h-lessons-frappe-asset-caching.md`, `docs/adr/README.md`,
  `OPEN_DECISIONS.md` and `OPEN_WORK.md`. The 2026-11-20 entry below was rewritten to the new numbers.
- Work items moved the same way (Brian's request): the same pull requests add `W-045` (#2 and
  #6), `W-046` (#3) and `W-047` (#4), which collided with this branch's `W-045` to `W-047`.
  Ours are now **`W-048`** (hot-swap follow-ons review), **`W-049`** (incremental build) and
  **`W-050`** (CDN verification); references updated in `AGENTS.md`, `OPEN_WORK.md`,
  `ADR-085` and the 2026-11-20 entry below. Not fixable here: #2 and #6 both claim `W-045`
  between themselves.

---

## 2026-11-20 (stale app JavaScript after a deploy; `ADR-085` proposed)

A client's users kept running an app's old form script for hours after a correct deploy. The
cause is shared by every cairn target serving an app that lists plain `/assets/...` paths in
`app_include_js`: those URLs never change, and the recipe's frontend sends no `Cache-Control`,
so a CDN or browser picks its own lifetime (4 hours behind Cloudflare). Nothing here is accepted.

- **Lessons:** `docs/technical/04h-lessons-frappe-asset-caching.md` (new), indexed in
  `04-lessons-learned.md`.
- **`ADR-085`** (new, `exploratory`, `needs_user`): the frontend sends `immutable` for hashed
  bundles and `no-cache` for other `/assets` files. Queued in `docs/open/OPEN_DECISIONS.md`.
- **`W-048`** (blocked on `ADR-081`): five hot-swap follow-ons seen in a downstream fork of
  `reconcile.py`. **`W-049`** (deferred): incremental build that runs `bench build`.
  **`W-050`** (blocked on `ADR-085`): verify CDN behaviour, then document it.
- **`ADR-081`, first open point answered (Brian):** a few seconds of mixed versions during a hot
  swap is acceptable; no paired blue/green for now. The ADR stays `exploratory`; two points remain.
- **`ADR-086`** (new, `exploratory`, `needs_user`): how traffic reaches the frontend, `none`,
  `bundled` or `external`, from Brian's three host cases. Queued in `docs/open/OPEN_DECISIONS.md`.
- **Client names removed** from the working tree (docs, archive, two `reconcile.py` comments,
  two test fixtures), replaced by generic wording. Git history is unchanged.

---

## 2026-11-17 (opt-in hot swap proposed, `ADR-081`, `BR-DEPLOY-025`)

**Health probe names the site (`BR-DEPLOY-017`).** Frappe picks the site from `X-Frappe-Site-Name` or Host and has no default-site fallback, so a probe of `localhost` answered 404 on a client's healthy production target. Both probes now send `X-Frappe-Site-Name: <site>`.

**First live hot swap (prod target).** Site stayed up; nginx now reloads right after the old backend retires, closing a 30 second hang (`ADR-081`).

A client runs user acceptance testing on its staging target and asked for a converge
that does not take the site down. Contributed as a pull request; nothing here is approved yet.

- **`BR-DEPLOY-025`** (new, proposed). `[deploy] strategy = "hot-swap"` in the descriptor
  migrates from a one-off container of the new image, starts the new web containers beside the
  old ones, then retires the old ones. Sequence, limits and rejected alternatives are in
  `ADR-081` (`exploratory`), tracked in `docs/open/OPEN_DECISIONS.md` with three open points.
- **`BR-DEPLOY-003`, `BR-DEPLOY-016`** amended to name `recreate` as the default strategy.
  Behavior is unchanged for every existing descriptor.
- **Recipe entrypoint** now leaves `sites/assets` alone when the link already points at the
  container's baked assets (`BR-VEND-001`). Images rebuild once, since the recipe changed.
- `userdocs/reference/target-descriptor.md` documents `[deploy]`. Implementation index row and
  `W-044` (live verification) added. Unit-tested only; never run on a real target.

---

## 2026-11-06 (`cairn-adopt cp` and `container-info`; data boundary amended, `ADR-080`)

Brian followed `userdocs/guides/restoring-a-backup.md` on a live VPS and the step 3 container
lookup came back empty. The page assumed the reader knew their compose project name; on his
target it is `erpnext`, matching neither client nor site. With the right name the label filter
worked, so the command was sound and the page was not.

Brian then asked for two verbs:

- **`BR-CLI-032` `cp`** (new). Brian decided: allowed, both directions, with `BR-DATA-003` and
  `BR-DATA-006` amended so an operator-directed transfer is the operator acting rather than
  cairn moving data. Rationale and the rejected alternative are in `ADR-080`. Three details of
  the requirement are Claude's proposals awaiting Brian's review, listed in `ADR-080`.
- **`BR-CLI-031` `container-info`** (new). Brian decided: the descriptor's project only, with
  columns service, name, ID, image, status. Claude's proposals awaiting review: sorting by
  service, including stopped containers (`ps --all`), reading the project name back from
  compose, and a sentence instead of a bare header for an empty project.

The restore guide's step 3 now uses `cairn-adopt cp` and says outright that it runs on the
target, not in the container shell step 2 leaves open. The project-name lookup is gone from the
guide, since `cp` needs none. `userdocs/target/operating.md` and `userdocs/reference/cairn-adopt.md`
document both verbs. Neither verb has been run against a live target: they were written on a
workstation with no Docker engine. Unknowns to check on a real host: compose's `ps` JSON field
names on the target's compose version (`ID`, `Service`, `Status`, `Project` assumed), and whether
`cp` reaches a container of a held, stopped stack.

`docs/technical/05-implementation-index.md`'s word ceiling raised 2300 -> 2600 at Brian's
direction (the file sat at 2299 before the new row). Raised rather than split because it is one
table with no clean seam; the allowlist note names the long Completion Judgment cells as the
thing to trim next time.

---

## 2026-11-06 (userdocs: operator how-to for restoring a database backup)

New `userdocs/guides/restoring-a-backup.md`, linked from the Guides index and the mkdocs nav.
cairn's scope is unchanged. `BR-DATA-003` and `ADR-013` still keep restore out of cairn. The
page documents the operator running Frappe's own `bench restore` by hand, as `ADR-013` says
operators remain free to do. No new `BR`/`ADR` id: the page is documentation and changes no
behavior.

Brian settled three choices for the page (2026-11-06):

- **Scope:** cover both a backup already on the sites volume and one brought in from another
  site. The second case shows a raw `sudo docker cp` into the bench container, found by its
  compose labels, because no cairn verb transfers files. The page also covers the data
  `encryption_key` step a cross-site restore needs (`bench --site … set-config encryption_key`).
- **Reconcile during a restore:** the page has the operator stop `cairn-reconcile.timer`
  before restoring and start it again after. `cairn-adopt stop` can't serve, since it takes
  down the containers the restore runs in.
- **Placement:** Guides, not Target.

`bench restore`'s flags and prompts, the backup file naming, and the `encryption_key` /
`backup_encryption_key` split come from reading Frappe 16.20.0's source. The claim that
`cairn-adopt restart` runs `bench migrate` comes from `lifecycle.restart` → `reconcile.run_locked`:
the stack is down, so the pass converges. The page's footer says none of it has been exercised
against a live target.

---

## 2026-09-29 (`bump_version.sh`: the version bump re-locks)

New `bump_version.sh` at the repository root, beside `push_to_pypi.sh`. Tooling, so a
`docs/CHANGELOG.md` entry and no `BR`/`ADR` id (`01-documentation-conventions.md`'s
process/product rule). `uv.lock` re-locked from `0.4.9` to `0.4.15`.

`pyproject.toml` is the single source of truth for the version, but `uv.lock` records the whole
resolved graph and this project is a node in it, so the lock carries a copy. uv keeps the two in
step whenever it runs — and a bump done by hand never runs uv. The lock sat at `0.4.9` for seven
weeks and five bumps; `uv.lock` and the installed `.dist-info` share a timestamp of 2026-08-08
16:13, the last time uv ran at all. Nothing warned about it.

The script bumps the patch level (or takes an explicit version), then runs `uv lock`. Re-locking
at the *current* version is deliberately not an error — it is how a drifted lock is repaired
without inventing a release, and it is how today's drift was cleared. `--check` verifies the two
agree and changes nothing, so it suits a pre-push hook or CI; it is the guard the manual routine
never had.

Correcting a claim made earlier in the session: a `uv sync` would **not** have installed the
stale `0.4.9`. uv detects the drift (`uv lock --check` reports it) and re-resolves. The stale
venv was stale because uv had not run, not because the lock would have imposed it.

---

## Archived entries

Older entries are moved out once this file grows past its word-count budget
(`.docs_check_allowlist`), by `tools/changelog_rotate.py` — each archive covers a
contiguous range, newest-first within it same as here.

- [CHANGELOG-2026-07.md](archive/CHANGELOG-2026-07.md)
- [CHANGELOG-2026-08-03.md](archive/CHANGELOG-2026-08-03.md)
- [CHANGELOG-2026-08-04-early.md](archive/CHANGELOG-2026-08-04-early.md)
- [CHANGELOG-2026-08-04.md](archive/CHANGELOG-2026-08-04.md)
- [CHANGELOG-2026-08-04-to-2026-08-05.md](archive/CHANGELOG-2026-08-04-to-2026-08-05.md)
- [CHANGELOG-2026-08-05-to-2026-08-06.md](archive/CHANGELOG-2026-08-05-to-2026-08-06.md)
- [CHANGELOG-2026-08-06.md](archive/CHANGELOG-2026-08-06.md)
- [CHANGELOG-2026-08-06-to-2026-08-18.md](archive/CHANGELOG-2026-08-06-to-2026-08-18.md)
- [CHANGELOG-2026-08-18-to-2026-08-19.md](archive/CHANGELOG-2026-08-18-to-2026-08-19.md)
- [CHANGELOG-2026-08-19-to-2026-08-20.md](archive/CHANGELOG-2026-08-19-to-2026-08-20.md)
- [CHANGELOG-2026-08-20.md](archive/CHANGELOG-2026-08-20.md)
- [CHANGELOG-2026-09-02-to-2026-09-28.md](archive/CHANGELOG-2026-09-02-to-2026-09-28.md)
- [CHANGELOG-2026-09-29.md](archive/CHANGELOG-2026-09-29.md)
- [CHANGELOG-2026-09-29-2.md](archive/CHANGELOG-2026-09-29-2.md)
- [CHANGELOG-2026-09-29-3.md](archive/CHANGELOG-2026-09-29-3.md)
