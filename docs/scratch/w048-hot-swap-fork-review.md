---
status: exploratory
owner: technical
purpose: Claude's review of the downstream fork's hot-swap follow-ons (W-048); findings and recommendations only, nothing agreed
---

# W-048 review: the downstream fork's hot-swap changes

**Written:** 2026-12-24 by Claude. **Nothing here is agreed.** Every recommendation is Claude's
own and needs Brian's confirmation before it is recorded anywhere as settled.

**Source read:** the downstream fork (the repository PRs #2 to #6 come from), its hot-swap follow-on branch, commits
`2b6eb3e`, `62fc738`, `a696a90`, `19786b7` (all 2026-11-17), diffs of `src/cairn/reconcile.py`
and its tests. I read the code. I did not run any of it. Where a claim below depends on
behaviour I did not observe, it says so.

## Why this review matters beyond the five-item row

`W-048` lists five follow-ons. The code holds **seven** changes. And, found while checking:

> **All seven are already in the tip of PR #2** (and so of #3 to #5), not only in the fork's
> own branch. None is in `version-16`. PR #2 is titled "End every converge with a deploy
> record", but merging it would also adopt every change below, including two that cross the
> data-plane boundary (`BR-DATA-002`).

I checked this by searching each PR tip's `reconcile.py` for each change's symbols. (The
fingerprint constant is absent from #4 and #5 because #4 rewrote it.)

## The seven changes

| # | Change | Commit | In the `W-048` row? |
| --- | --- | --- | --- |
| 1 | Copy the old frontend's built assets into the new one; keep 24 h | `a696a90` | yes, item 1 |
| 2 | Drop Frappe's `assets_json` Redis key, on **both** the hot-swap and the default recreate path | `62fc738` | yes, item 2 |
| 3 | Skip `bench migrate` when a fingerprint of schema files matches | `a696a90`, `19786b7` | yes, item 3 |
| 4 | 5 s stop grace for `frontend` and `websocket` | `2b6eb3e` | yes, item 4 |
| 5 | Drain old workers with one SIGTERM, tracked in `/run/cairn/drained-workers` | `a696a90` | yes, item 5 |
| 6 | Send a `version-update` realtime event; run `bench clear-cache` when migrate was skipped | `a696a90` | **no** |
| 7 | Pin the new frontend's nginx to the new backend by `sed` on its generated config | `19786b7` | **no** |

## A test for "does this belong in official cairn"

Brian's stated stance: official cairn serves the broadest ERPNext audience, even if the fork
and upstream part ways. I used these questions, which are my own framing:

1. Does it respect the hard boundaries (`ADR-022`, `BR-DATA-002`) and statelessness (`ADR-026`)?
2. Is the problem general, or specific to one team's setup (a CDN in front, a UAT
   team on staging, Frappe v16, one topology)?
3. Is it fixed at the root, in the recipe cairn owns (`ADR-059`), or patched from outside?
4. Does it trade correctness for speed on a default path?
5. Does it lean on Frappe or frappe_docker internals that can change without notice?

## Findings by change

### 1. Carry assets: general problem, defective implementation

- **Problem is real but already accepted.** `ADR-081` records that a page from one version can
  ask the other frontend for a bundle it lacks, and Brian accepted that window on 2026-11-20.
  This change shrinks the window; it is an enhancement, not a missing piece.
- **Defect (from reading the code).** The retention test is `find ... -mmin +1440`, run right
  after `tar -xf - --skip-old-files`. GNU tar restores each file's archived modification
  time, so the age is measured from when the old image was **built**, not from when the file
  was carried. If the old image is more than 24 hours old, its files are carried and deleted
  in the same command. A deploy after a weekend would carry nothing.
- Builds a `docker exec | docker exec` pipeline from interpolated shell strings and assumes a
  fixed asset layout (`apps/*/*/public/dist assets/js assets/css`).

### 2. Drop `assets_json`: a real v16 problem, but it crosses the boundary

- **Problem looks real.** The commit message reports it found live on staging: with developer
  mode off, Frappe 16 keeps `assets.json` in Redis with no expiry, so pages name the previous
  image's bundles. This bears directly on `ADR-085` and `04h-lessons-frappe-asset-caching.md`.
- **Boundary.** It runs `bench execute frappe.client_cache.delete_value`. `BR-DATA-002`:
  "cairn MUST NOT run `bench execute`, `frappe` library code, or any arbitrary data-manipulation
  command." `ADR-022` calls this a hard invariant. The fork's docstring argues it is "cache
  bookkeeping, not data". That is an argument for changing the boundary, and only Brian can
  decide that.
- **It changes the default path.** The drop was added to `converge` (the `recreate` strategy
  every user gets), not only to hot swap. The commit says the recreate path needs it "for the
  same reason", but I saw no evidence of it on that path. `bench migrate` clears Frappe's
  caches, so whether the key survives a recreate is unproven.
- **Defect.** `drop_asset_map` calls `compose_run`, the helper used for steps that must
  succeed (it is how `bench migrate` runs). It looks like a failure there would halt the pass:
  in `converge`, after a successful migrate and before the health check; in `hot_swap`, after
  the old backend is already gone and before the workers are replaced. The same commit's later
  helper (`bench(..., required=False)`) shows the authors knew how to make a step best-effort.
  I did not run it to confirm that `compose_run` raises.
- **Coupling.** `frappe.client_cache` is a Frappe-internal API. I don't know which Frappe
  versions cairn commits to supporting, so I can't say what happens off v16.

### 3. Skip migrate by fingerprint: I recommend against, for the default path

- **What it buys.** Speed only. `ADR-081` migrates from the new image **while the old stack
  keeps serving**, so a migrate costs deploy time, not uptime. Skipping it saves seconds to
  minutes of a background step.
- **What it risks.** `bench migrate` does much more than schema: patches, fixtures,
  customizations, scheduler sync, search index, and every app's `after_migrate` hooks. A
  fingerprint that is wrong skips a step silently, leaving code and database out of step.
  That is a worse failure than a slow deploy. It also amends `BR-DEPLOY-016` ("migrate after
  every image enable"), which `BR-DEPLOY-003` and rollback safety lean on.
- **Known gap (the earlier finding).** The fingerprint hashes `hooks.py` and data files but
  not the Python those hooks call. Changing what an `after_migrate` function does leaves the
  hash unchanged, so the migrate is skipped. PR #4 reworked the fingerprint per file; I
  have not read it for this gap.
- **Smaller defects.** `find $(dirname */*/hooks.py)` is unquoted, and misbehaves if no app
  matches the glob or a path has an odd character. When a skip happens, `bench clear-cache`
  stands in for what migrate would have cleared, which is itself frappe code (change 6).
- **Fit.** The motivation is the fork authors' workflow: about 35 of 300 staging merges
  changed only print formats and similar, per PR #4. That is a fair cost for them, but not
  evidence for the typical user.

### 4. Shorter grace: fixes a symptom; the cause is in the recipe

- The code comment says PID 1 in the frontend is bash and "drops Docker's stop signal", so
  `docker stop` always waits out the full grace. The fork's remedy is a shorter timer.
- **Trade-off.** After `nginx -s quit`, the container is killed at 5 s. A request through the
  old frontend to the old backend that takes longer than 5 s is cut, although the old backend
  would have finished it inside its 30 s.
- **Root-cause alternative (my hypothesis, not checked).** cairn owns the recipe. If the
  frontend's entrypoint `exec`s nginx, or the service uses `init: true`, the container would
  exit as soon as nginx finishes quitting, with no timer to tune. That helps every user, not
  only hot-swap users. I did not read the recipe's frontend entrypoint to confirm.

### 5. Worker draining: sound idea, state and cleanup problems

- **Idea.** Long RQ jobs (imports, reports) are common in ERPNext, so avoiding a kill at the
  end of the grace is a real concern. `ADR-081` currently says to set `stop_grace_period`.
- **State.** `/run/cairn/drained-workers` is durable-ish state (tmpfs, so cleared on boot).
  `BR-DEPLOY-003a` says cairn "deliberately does not keep" durable state (`BR-DEPLOY-019`,
  `ADR-026`). Why it was added: a second SIGTERM is RQ's cold shutdown, and a re-run pass
  would send one. That is a real hazard, and the answer should be stateless.
- **Cleanup defect.** `remove_drained_workers` runs `docker rm` on **every exited container**
  of those services, not only the ones it drained. A worker that crashed before the swap is
  deleted with its logs. This is the same loss `W-051` is meant to prevent.
- **Unverified.** Whether a drained worker stays down under the compose file's restart policy
  (`docker kill` and `restart: unless-stopped` or `always`). Needs a live test.

### 6. Realtime event and `clear-cache`: nice for users, crosses the boundary

- The `version-update` event makes open browser tabs offer a refresh. Frappe already sends it
  at the end of migrate, before the new code serves, so the fork's repeat has a point.
- Both calls go through `bench` against the running backend: `bench execute
  frappe.publish_realtime` is exactly what `BR-DATA-002` forbids. Best-effort handling is done
  correctly here (`required=False`).

### 7. nginx pin by `sed`: root cause belongs in the recipe

- **Problem.** nginx resolves `backend` once, so during a swap it can address the old
  container, and once that stops, requests hang until the connect timeout. Real and general.
- **How it is fixed.** `sed -i` on `/etc/nginx/conf.d/frappe.conf` inside the running
  container, matching frappe_docker's `upstream backend-server` and `socketio-server` names.
  It couples cairn to a rendered file's path and names, edits a container's filesystem (lost
  when the container restarts and re-renders its template, as the docstring admits), and
  needs a reload.
- **Root-cause alternative (my hypothesis, not tested).** The recipe's nginx template could
  re-resolve its upstreams (a variable in `proxy_pass` with `resolver 127.0.0.11`), which
  also fixes the plain case of a backend recreated by `compose up` getting a new address.
  That would help every user and need no `sed`. Worth a test before relying on it.

## Recommendations (Claude's own; none accepted)

**1. Do not merge PR #2 (or #3 to #5) as they stand.** Their tips carry all seven changes.
Ask the authors to rebase so each PR holds only its own change, and to bring the seven in
as separate proposals, each with a requirement and an ADR. A comment on PR #2 is outward
facing; I would draft it for Brian's review and post nothing without his go-ahead.

**2. Hold the data-plane boundary until Brian rules otherwise.** Changes 2 and 6 (and the
`clear-cache` in 3) are covered by `BR-DATA-002`. Before any ruling, find out what Frappe v16
actually needs: does `bench clear-cache` (a documented command, no arbitrary code) drop
`assets_json`? If yes, the narrow option is to allow that one command and keep forbidding
`bench execute`. **Source check (above): it does.** So the narrow option is available: allow
`bench clear-cache` only, as a hot-swap step after the old backend is gone, and do not add it
to the `recreate` path. Brian's ruling is still needed to amend `ADR-022` and `BR-DATA-002`.
A live confirmation can ride with `W-044`.

**3. Re-solve 4 and 7 in the recipe, not in `reconcile.py`.** Both are caused by recipe
behaviour cairn owns, and a fix there helps users who never enable hot swap.

**4. Keep `migrate after every image enable`.** Do not adopt change 3 into the default path.
If it is ever taken, make it a separate opt-in descriptor key, off by default, with its
`after_migrate` gap closed. Speed on a staging target is the fork authors' need, and they can
keep it in their fork.

**5. Defer changes 1 and 5.** Change 1 improves a window Brian already accepted, and is
defective as written. For change 5, keep `ADR-081`'s behaviour (SIGTERM, then the grace; the
operator sets `stop_grace_period`) until a stateless design exists.

**6. `W-048` should become a set of narrower items** once Brian agrees this review: one for the
PR split, one for the boundary question (with the `bench clear-cache` test), and one per
recipe fix. I have not edited the row.

## Source check on Frappe v16 (added 2026-12-24)

Read from a shallow clone of `frappe/frappe`, branch `version-16`, commit `1e59ebb`
(2026-12-22). **Read, not run.**

- `assets_json` is cached in Redis through `frappe.client_cache` with `shared=True`, only when
  `developer_mode` is off (`frappe/utils/__init__.py`, `get_assets_json`). It has no expiry. On
  a miss it is rebuilt from the running image's own `assets/assets.json`.
- **`bench clear-cache` does delete it.** The command calls `frappe.clear_cache()`, whose
  "everything" branch ends with `frappe.cache.delete_value(bench_cache_keys, shared=True)`, and
  `bench_cache_keys = ("assets_json",)` (`frappe/cache_manager.py`, lines 24 and 349). So a
  documented bench command does what change 2 does with `bench execute`.
- **Running workers drop their own copy.** `client_cache` subscribes to Redis's
  `__redis__:invalidate` channel, so deleting the key from another process pops it from each
  gunicorn worker's memory (`frappe/utils/redis_wrapper.py`, `_handle_invalidation`). Not yet
  seen working on a live stack.
- **`bench migrate` already clears it, at its start** (`frappe/migrate.py`, `setUp` calls
  `frappe.clear_cache()`). This explains the fork's finding and also shows its limits:
  - In a **hot swap**, migrate runs while the old backend still serves. The old backend
    rebuilds the key from its own (old) file, so the new backend later reads stale names. A
    clear after the old backend is gone is therefore needed. The fork is right about that.
  - In the default **`recreate`** path, the old stack stops before the new one starts, and
    migrate clears the key before anything can write stale names. Nothing suggests change 2's
    drop is needed there.
- **Cost of `bench clear-cache`.** It clears all of the site's cache keys, not only
  `assets_json`. `bench migrate` does the same at its start, so the effect is not new.

## What I could not check

- Whether anything here behaves as the code reads. I ran none of it.
- Which Frappe versions cairn is committed to supporting.
- The recipe's frontend entrypoint and nginx template (relevant to 4 and 7).
- Whether PR #4's rewritten fingerprint closes the `after_migrate` gap.
- The text of PRs #2 to #5 beyond their descriptions and file lists. Whether each of the seven
  has its own requirement or ADR in the stack, I did not check.
