---
status: authoritative
owner: technical
purpose: ADR-081 — opt-in hot swap; migrate from the new image first, then start the new web containers beside the old ones before retiring them
---

# ADR-081 — Hot swap migrates first, then replaces the web tier side by side

**Proposed:** 2026-11-17 (a client, contributed as a pull request). **Decided:** 2026-12-24
(Brian accepted it, with all three open points answered).

**Adds:** `BR-DEPLOY-025`. **Amends:** `BR-DEPLOY-003`, `BR-DEPLOY-016` (both now name
`recreate` as the default strategy). **Relates to:** `ADR-014`, `ADR-025`, `ADR-037`.

## Context

`reconcile` recreates the stack in place (`BR-DEPLOY-016`): `compose up -d` stops each old
container and starts its replacement, then `bench migrate` runs in the new `backend`. Two gaps
follow, and both are visible to users:

1. The site is down from the moment the old `backend` stops until gunicorn has booted the new
   one, preloaded Frappe, and the frontend can reach it.
2. The new code serves requests before `bench migrate` has run, against the old schema.

A client runs user acceptance testing on its staging target. Every converge there
interrupts the testers.

## Decision

A new optional descriptor table, `[deploy] strategy`, with `recreate` (the default, today's
behavior unchanged) and `hot-swap`. Under `hot-swap`, a pass with a running stack does this:

1. **Pull**, as today.
2. **Preflight, before any change.** Read the rendered compose file. If `backend`,
   `websocket` or `frontend` publishes a host port or sets `container_name`, a second
   container cannot start, so halt and change nothing. If the new image's `apps` directory
   differs from the running image's, take the recreate path for this pass and say so:
   `apps.txt` lives in the shared sites volume, so old and new code cannot both match it, and
   adding an app is the operator's act (`ADR-037`).
3. **Configurator and migrate from the new image**, as `compose run --rm --no-deps` one-off
   containers, while the old stack keeps serving. Migration still follows every image enable;
   it now happens before the new code takes traffic. The old code meets a schema that only
   gained objects (`ADR-014`).
4. **Start the new web containers beside the old ones**, in the order `backend`, `websocket`,
   `frontend`, with `compose up -d --no-deps --no-recreate --scale <service>=<n+1>`. Each must
   answer before the next starts. The new `backend` is probed from inside itself, because the
   service name resolves to both containers during the swap. `frontend` is last because its
   nginx resolves `backend` once, at start.
5. **Retire the old containers**: `frontend` first, so no new request reaches the old
   `backend`, then `backend` with a 30 second stop grace for gunicorn. Reload the new frontend's
   nginx at once, so it stops addressing the old backend, then retire `websocket`. On a client's
   production target a reload after the `websocket` step left about 30 seconds of
   hung requests: the removed backend's address answers nothing, so nginx waits for its connect
   timeout instead of failing over. Each old container is removed with `docker rm -v`
   (see "Removal takes the anonymous volumes").
6. **Recreate the other services that run the image** (workers, scheduler) in place. Only one
   scheduler runs at a time.
7. **Verify health**, as today.

A first deploy, or a stack that is down, has nothing to keep serving and takes the recreate
path whatever the descriptor says.

**A candidate that never answers** is removed, with every candidate started before it, and
the pass halts and reports (`ADR-025`). The old containers never stopped, so the old code keeps
serving. This is cleanup of a container that never took traffic, not a rollback: the image was
never enabled, and the migration is not undone.

The recipe's entrypoint no longer removes and recreates `sites/assets` when the link already
points at the container's baked assets. Without that, every new container started during a
swap would remove the link under the running frontend for a moment.

## What it does not do

- **Mixed versions for a few seconds.** Between step 4's `frontend` and step 5, old and new
  code both serve. A page rendered by one version can ask for JS or CSS bundles that the other
  frontend does not have. This happens only when the bundles changed in the release. Removing
  it needs paired blue/green stacks, which the compose layout does not offer today. Brian
  accepted the window on 2026-11-20; blue/green is not planned for now.
- **The outer proxy must resolve `frontend` per connection.** Caddy and Traefik do. A Caddy
  `lb_try_duration` lets a request that lands as the old frontend stops retry instead of
  failing.
- **Workers are recreated in place.** They get SIGTERM and Docker's stop grace period. A long
  job needs the operator to set `stop_grace_period` on the queue services.
- **Not verified on a live target.** The sequence is unit-tested against a fake compose
  project. Compose's `--scale` with `--no-recreate` is expected to keep the old container and
  add one from the current definition; that needs confirming on a real host.

## Rejected alternatives

- **Hot swap as the default.** It asks more of the compose file and has not run on a real
  target. Opt-in keeps every existing descriptor converging as it does now.
- **Migrate after the swap, as `recreate` does.** That keeps the window where new code serves
  an old schema, which is the window this decision exists to close.
- **Restart only gunicorn inside the running container.** The image is immutable; new code
  means a new container.

## Open for Brian

1. ~~**Paired blue/green** to remove the mixed-version window: worth the compose changes, or is
   a few seconds acceptable?~~ **Answered by Brian, 2026-11-20:** a few seconds of mixed
   versions is acceptable; no paired blue/green for now.
2. ~~**The 30 second stop grace** for the old web containers: a constant, or a descriptor key?~~
   **Answered by Brian, 2026-12-24:** a constant for now, no descriptor key. See "Decisions
   recorded 2026-12-24" below.
3. ~~**Removing a failed candidate**: is that consistent with "never roll back", or should the
   pass leave it running for inspection?~~ **Answered by Brian, 2026-12-24:** remove it, and
   capture its logs first. See below.

Brian then accepted `ADR-081` as a whole on 2026-12-24.

## Decisions recorded 2026-12-24

Claude proposed both answers with the reasoning below; Brian confirmed them.

### The stop grace stays a constant (`STOP_GRACE_SECONDS`, 30)

- **What it is.** `docker stop -t 30` on the old `backend`, so gunicorn can finish in-flight
  requests before it is killed. The value matches gunicorn's own graceful timeout in the recipe.
- **Why not a descriptor key.** Every key is documentation, validation and tests to maintain, and
  nobody has asked for one. A key would also be a second place to say what the compose file
  already says: the operator owns the compose file (`ADR-074`), and this ADR already tells
  operators to set `stop_grace_period` on queue services that run long jobs.
- **The caveat that was weighed.** The grace only helps if it is at least gunicorn's graceful
  timeout, and an operator who changes gunicorn's timeout in their compose file would leave
  cairn's constant stale. Accepted for now because the recipe is cairn's own and the default
  is the common case.
- **If the need appears.** Prefer reading the service's `stop_grace_period` from the rendered
  compose file (cairn already reads that file in the preflight) over adding a descriptor key.
  That would be a new decision.
- **Per-service graces.** `W-048` item 4 (a 5 second grace for `frontend` and `websocket`) is
  the same area and is to be ruled on in the same pass as that review. This answer does not
  accept it.

### A failed candidate is removed, after its logs are captured

- **Consistent with "never roll back".** `BR-DEPLOY-018` forbids moving the image back or undoing
  the migration. Removing a candidate does neither: the old containers never stopped and the
  image was never enabled. The failure message already says the migration stays applied.
- **Why not leave it running for inspection.** During a swap the service name `backend`
  resolves to both containers, so a half-started candidate could take real traffic. A later
  pass would also count the leftover as an old container and get its `--scale` arithmetic
  wrong.
- **The gap this answer closes.** The code ran `docker rm -f` on every candidate and kept
  nothing, so the report said why the probe timed out but not why the container failed. Removal
  threw away the evidence that inspection was meant to provide.
- **The rule.** Before removing a candidate, `reconcile` captures the last 100 lines of that
  container's log (a fixed constant, like the stop grace) and includes them in the failure
  report on stderr (`BR-DEPLOY-019`: log only to stdout and stderr). It does this for every
  candidate it started, not only the one that failed. Brian set the length at 100 on
  2026-12-24 (Claude had suggested 50). The requirement is recorded in `BR-DEPLOY-025`;
  implementation is `W-051`.
- **Not sent to the failure webhook.** An earlier draft of this section said the webhook
  (`BR-DEPLOY-020`) may carry the same text. Struck 2026-12-24: the webhook payload is defined
  as environment, failed step, image digest, timestamp and error summary, with no logs, and
  it POSTs to an operator-configured outside URL, while a container's log can hold a
  connection string or a site name. Brian agreed.

### Removal takes the anonymous volumes

*Proposed by Jack O'Regan Kenny (PR #5), reimplemented here against `version-16`. Brian
approved reimplementing it on 2026-12-24 (rather than cherry-picking). The wording of this
section is Claude's draft and awaits Brian's review.*

- **The problem.** The image declares `logs` and `sites` as volumes. Every container therefore
  gets an anonymous `logs` volume, holding that container's log files. A plain `docker rm`
  keeps it, and a hot swap replaces every container that runs the image on every deploy, so
  each deploy left several volumes behind. The PR reports a staging disk at 99%, and 23 such
  volumes on a local stack after six deploys.
- **The rule.** Every container a swap removes, the failed candidates and the retired web
  containers, is removed with `docker rm -v`. `-v` removes only anonymous volumes; a named
  volume is never touched.
- **What it depends on.** The `sites` volume survives only because the compose file mounts it
  as a named volume or a bind mount. The compose file cairn writes does (`sites:` in
  `src/cairn/recipe/compose.yaml`), but the operator owns it after the first write
  (`ADR-074`). A compose file that left `sites` unmounted would give a container an anonymous
  `sites` volume, and `-v` would delete it with the container. The preflight does not check
  for this today. Brian agreed on 2026-12-24 to leave it documented and add no guard: a stack
  without a shared `sites` volume cannot serve a site, so the risk is mostly theoretical.
- **Not done here.** Volumes already left on a target are not removed. `docker volume prune`
  (Docker 23 and later: unused anonymous volumes only) clears them once, by the operator.
  Workers and the scheduler are recreated by `compose up`, not removed by cairn, so they are
  outside this rule. Whether recreation leaves volumes behind has not been checked.
- **Claude's addition, not yet confirmed by Brian.** A log line in the failure report is cut at
  500 characters and control characters (colour codes) are dropped, so one enormous line
  cannot flood the terminal. The report also names any candidate that could not be removed,
  instead of saying all were.
- **Order with the log capture.** A candidate's log tail is read with `docker logs`, before
  the removal; the removal does not lose it.

*(BR-DEPLOY-003, BR-DEPLOY-003a, BR-DEPLOY-016, BR-DEPLOY-018, BR-DEPLOY-025, BR-VEND-001)*
