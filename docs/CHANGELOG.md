# Documentation Changelog

Per the Scribe Coding working agreement (`/CLAUDE.md`), this file records revisions to
the project's **living documentation** — requirements, decisions, and design records —
so conflicts can be reconciled against the docs rather than by interrupting the user.

Newest entries first. Dates are absolute. This tracks *documentation* changes; source
code changes live in git history.

---

## 2026-12-27 (retention N = 2 confirmed; `BR-BUILD-015` extended for the parent)

- **Brian confirmed N = 2** (`BR-BUILD-021`, `ADR-087`): `prune` keeps the newest two parents per
  image name.
- **`BR-BUILD-015` extended** (Brian asked; the wording is Claude's, not yet read by Brian): the
  `builder` stage tag is unchanged and podman only; the parent is protected by its own tag
  `cairn-parent/<image_name>:<input hash>` (one per hash, bounded by retention), and is built on
  Docker as well as podman. Still not implemented.
- **Verified:** one cold build of the final `Containerfile` on Podman: exit 0, 1,417 s, `uv pip check`
  passed, layer 3.91 GB. Not run on Docker.
- **`BR-BUILD-021` made exact (Brian, 2026-12-27):** the ERPNext entry is the app named `erpnext`.
  When it is missing, or a custom app is listed before it (`BR-BUILD-003` forbids reordering), the
  parent is Frappe only, every app installs in the child, and cairn prints a notice.
- **Code, first module:** `tagging.parent_apps`, `parent_notice`, `parent_input_hash` and
  `parent_tag` (`cairn-parent/<image_name>:<hash>`), with tests. Nothing builds or uses them yet.
- A missing `---` rule after this entry broke `test_the_real_changelog_round_trips_byte_for_byte`; fixed.

---

## 2026-12-26 (cache mount, dependency check, parent-image details, lessons document: `BR-BUILD-020`, `-021`, `-022`, `ADR-087`)

- **`BR-BUILD-020`:** Brian confirmed the requirement and accepted the mechanism (`OQ-010`
  resolved and removed): a build cache mount `--mount=type=cache,id=cairn-yarn-uv,target=/home/frappe/.cache,uid=1000,gid=1000`
  on the `bench init` step. The `id` keeps cairn's cache apart from other tools'. Measured on one
  laptop, one build each: layer 8.66 GB to 3.91 GB, cold build 2,020 s to 1,403 s.
- **`ADR-087`, `BR-BUILD-021`:** Brian accepted a cairn-built parent image with Frappe and ERPNext
  (tag a hash of its own inputs, the child's `FROM` by digest, local only, rebuilt rather than
  patched). He then agreed that the parent holds the manifest's ERPNext entry if any and installs
  first, that its tag is `cairn-parent/<image_name>:<input hash>`, and that **a retention rule is
  required** so parents cannot fill the disk; the default of keeping 2 is Claude's suggestion.
  `ADR-004` is amended in one place. **Not implemented.**
- **`OQ-011`** keeps one open point: dependency-conflict detection. A toy-app test showed a
  conflict is silent (`get-app` exits 0 while uv downgrades Frappe's Werkzeug), so Claude
  recommends `uv pip check` after the apps install; Brian has not answered.
- **Code, same day:** the `Containerfile`'s `bench init` step now carries the cache mount, with one
  test. The full recipe was not rebuilt with the final line (the measured builds used the mount
  without `id`); the `id` form was checked on a small image on Podman and Docker. A cache mount with
  an `id` is a new cache, so the first build after this change is cold and the old unnamed cache
  directory on a build host is no longer used.
- **`BR-BUILD-022`** (Brian asked for it, answering `OQ-011`, now removed): the `bench init` step runs
  `uv pip check` after the apps install and fails the build on a conflict. Verified with the same
  snippet in a small child build (a conflicting app fails, a clean one passes); the full recipe was
  not rebuilt with it.
- **New:** `docs/technical/04i-lessons-image-build-time.md` holds the measurements (phases, the
  layer's contents, the cache mount, three parent-image app builds, Docker 29.10.2 results). The
  requirements link to it instead of carrying tables.
- The wording of `ADR-087` and `BR-BUILD-021` was written after Brian's acceptance of the points;
  he has not read it.

---

## 2026-12-25 (the fixture sync is skipped when unchanged, `ADR-084`, `BR-DEPLOY-028`)

Reworked from Jack O'Regan Kenny's PR #4, after Brian's review, and accepted by Brian.

- The proposal skipped `bench migrate` automatically when no schema file's hash changed, and
  loaded content with an operator-named method after the swap. Both are set aside: a hash cannot
  see the Python behind an `after_migrate` hook, and running the operator's method is a second
  database touch (`ADR-022`).
- Frappe 16.20.0's own migrate has `--skip-fixtures`, and its fixtures step reads only each app's
  `fixtures/*.json`. The draft runs `bench migrate --skip-fixtures` when no fixture file changed
  between the images, with a note each time. Patches, the schema sync, customizations and the
  `after_migrate` hooks still run.
- **Correction after review, confirmed by Brian:** the first version
  compared the running image with the new one. A failed migrate can leave the running image
  holding fixtures the database never received, so the baseline is now a fingerprint, kept in
  `/run`, of what the last successful migrate finished with. It is cleared before each migrate
  and written after one succeeds. This also needs one image listing, not two, and the listing now
  runs before the stack is replaced on the recreate path.
- Brian settled the open points: both strategies, comparing Frappe's version is enough, a note
  and not a WARNING, an escape hatch (`[deploy] fixture_sync = "always"`), and to proceed
  without measuring. `W-055` keeps the measurement as a follow-up.
- PR #4 closes with thanks once this lands.

---

## 2026-12-25 (back-off after a failed converge, `ADR-083`, `BR-DEPLOY-027`)

Proposed by Jack O'Regan Kenny in PR #3 (2026-11-24) and accepted by Brian after a check against
standard cairn. A digest that fails to converge is remembered in `/run/cairn/failed-digest` and
waits 1, 5, 15, then 60 minutes before a later pass tries it again. A waiting pass changes
nothing and exits as a failure. A different digest, a converged stack, `reconcile --retry-now`,
`start` and `restart` end the wait.

- The problem is in standard cairn, not only the contributor's setup. With hot swap, every pass
  after a failed migrate migrates again, because the old image keeps running. The timer's
  interval is set by `setup-timer --interval`, which accepts any time span, so a short one
  retries often. Checked with the test suite's fake compose project, not a live host.
- A pass that fails to pull the image is not backed off (Brian's decision): pulling does not load
  the database, and a registry that is briefly down should not slow the deploy that follows.
- Reimplemented against `version-16`, not merged from #3, which sits on fork changes that are not
  here. `backoff.py` and its tests are Jack's, committed under his name; the integration is new.
- `userdocs/target/automation.md` said a failed pass was not retried in a loop. It is retried at
  the timer's interval. The page now says so and describes the back-off.
- `W-054` records a gap found along the way: on the recreate path a failed migrate is never
  retried. `W-046` is the live check. Not run on a real target.

---

## 2026-12-24 (every converge ends with a reconcile result, `ADR-082`, `BR-DEPLOY-026`)

Proposed by Jack O'Regan Kenny in PR #2 (2026-11-24) and accepted by Brian. A converging
`reconcile` pass ends with one `reconcile result` JSON line on stdout: strategy, which tables Frappe touched
during `bench migrate`, seconds per step, and, with `[probe] url` set, a summary of
what that URL answered during the pass. It observes only. Brian ruled out a shared prefix for
machine-readable lines, chose `reconcile result` as the term (the user documentation reserves
"deploy" for ordinary English), and deferred the question of sending the reconcile result to the
failure webhook until that webhook exists.

- Reimplemented against `version-16`, not merged from #2, which sits on fork changes that are not
  here. `reconcile_result.py` and its tests are Jack's, committed under his name; the integration is
  new. Client names and the fork's migrate-skip context are removed from the records.
- `userdocs/reference/target-descriptor.md` gains a `[probe]` section and a short section on the printed line, Jack's text, narrowed to
  say that only the `reconcile` command prints a reconcile result.
- Field names, chosen so none misleads: `strategy` (as the descriptor says), `tables_touched`
  (Frappe's own word, and its list can include name fragments such as `tabHas`), and the steps
  `start_new` and `stop_old` (`cairn-build retire` means something else). The descriptor section
  is `[probe]`, with keys `url` and `interval_ms`, because both configure only the URL probe. The
  settings class is `ProbeSettings`, since `ReconcileResult` is the data of one pass.
- Two fixes to `reconcile_result.py`, found in review and committed separately from Jack's file: a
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
`ADR-082`, `ADR-083` and `ADR-084` for the reconcile result, the retry back-off and the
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
- [CHANGELOG-2026-09-29-to-2026-11-17.md](archive/CHANGELOG-2026-09-29-to-2026-11-17.md)
