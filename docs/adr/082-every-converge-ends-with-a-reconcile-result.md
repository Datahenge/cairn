---
status: authoritative
owner: technical
purpose: ADR-082 — every converge prints one machine-readable reconcile result, with an optional probe that measures what users saw during the pass
---

# ADR-082 — Every converge ends with a reconcile result

**Proposed:** 2026-11-24 by Jack O'Regan Kenny, as pull request #2. **Decided:** 2026-12-24
(Brian accepted it, ruled out a shared prefix, renamed the marker from `deploy record` to `reconcile record` and then to `reconcile result`, and deferred the webhook question).

**Adds:** `BR-DEPLOY-026`. **Relates to:** `ADR-026`, `ADR-081`, `BR-DEPLOY-019`.

## Context

The contributor ran hot swap (`ADR-081`) on a staging target and reports that testers still
noticed some deploys. Nothing on a target says how long a converge's steps took, whether
`bench migrate` ran, or what a user saw meanwhile. The journal holds the progress lines, but
reading a duration from them means subtracting timestamps by hand, and they say nothing about
the site's answers. So "some deploys cause downtime" stays an impression, and a change meant
to remove downtime cannot show that it did.

## Decision

**One line per converging pass.** After every pass that starts to converge, `reconcile`
prints `reconcile result {…}` to stdout, as the last thing it prints, whether the pass succeeded
or failed. One JSON object on one line, so `journalctl -u cairn-reconcile.service | grep
'reconcile result'` yields one row per deploy and `jq` reads it. It holds:

- `environment`, `from` (the running digest, or null on a first deploy), `to`.
- `outcome`: `ok` or `failed`, and `error` with the failure's first line only. A failed hot
  swap's log tail (`BR-DEPLOY-025`) is on later lines of the exception and never enters the
  reconcile result.
- `strategy`: `recreate` or `hot-swap`, and `strategy_note` when hot swap was configured but not
  taken (first deploy, stack down, the app list changed).
- `migrate`: whether `bench migrate` ran and how long it took. When it ran, the tables Frappe
  touched during it, read from the `touched_tables.json` Frappe leaves in the site folder. cairn
  reads that one file with `exec backend cat`; it runs no SQL (`ADR-022`).
- `steps`: seconds per step (pull, configurator, migrate, start, start_new, stop_old, workers,
  health; only the steps the pass took).
- `probe`, when configured (below).

**An optional probe that sees what users see.** A new optional `[probe]` table takes
`url` and `interval_ms` (default 500, minimum 100). Jack's proposal named the table `[record]` and
the keys `probe_url` and `probe_interval_ms`; Brian found that name made no sense for two keys that
only configure the probe. With a URL set, a background
thread requests it from the host for the length of the pass: one request at a time, a
10 second timeout, any 2xx or 3xx counted as an answer. The summary holds `requests`,
`failed`, `p50_ms`, `p95_ms`, `max_ms` over answered requests, and `longest_outage_s`, the
longest unbroken run of failures. The operator points it at the public URL, through the outer
proxy, because that is the path users take. The health probe (`BR-DEPLOY-017`) runs inside
the stack on purpose, so it cannot answer this question.

**Observation only.** The reconcile result and the probe never change what the pass does, and
`BR-DEPLOY-016` is untouched: a migration still follows every image enable. A probe that cannot
start, a `touched_tables.json` that is missing or unreadable, or a reconcile result that cannot be built
is reported on stderr and left out of the reconcile result.

**Stdout only** (`BR-DEPLOY-019`). Under the timer, journald keeps the reconcile result. No file, no
history kept by cairn (`ADR-026`).

## Answers to the two open points (Brian, 2026-12-24)

- **The marker.** No shared prefix: nothing else prints a machine-readable line yet, so a prefix
  would be designed for lines that do not exist. The proposal's marker was `deploy record`. Brian
  renamed it to `reconcile record` the same day, because the user documentation reserves "deploy"
  for ordinary English and calls what cairn does "converge" or "reconcile". Later that day he chose
  `reconcile result`.
- **The webhook.** The reconcile result does not go to the failure webhook (`BR-DEPLOY-020`). That
  webhook is not built, and sending a reconcile result off the host is a decision for when it is.

## What it does not do

- **No alerting.** The reconcile result is the data such a webhook would want, but this decision does not
  send it anywhere.
- **No reconcile result for a converged, held or dry-run pass.** Those change nothing, and a reconcile result
  every 15 seconds would bury the ones that matter.
- **No reconcile result from `start` or `restart`.** Only the `reconcile` command prints one, and a
  pass with no printer starts no probe.
- **The probe measures one URL.** A cheap endpoint such as Frappe's `/api/method/ping` shows
  whether the site answers at all, not how a heavy page behaved.
- **`migrate.ran` is true on every pass today**, because `BR-DEPLOY-016` migrates after every
  image enable. The field exists so a future change to that rule can be measured.

## Rejected alternatives

- **Probe through `compose exec`, as the health check does.** Each probe would spawn a
  process, at about the cost of the interval, and would reach whichever `backend` compose
  picked. That is not what a user's request goes through.
- **Write the reconcile result to a file under `/var/lib/cairn`.** Contradicts `BR-DEPLOY-019`; journald
  already keeps it.
- **Human-readable summary only.** The point is to compare deploys over weeks. JSON on one line
  keeps that a `grep` and a `jq` away.

*(BR-DEPLOY-016, BR-DEPLOY-017, BR-DEPLOY-019, BR-DEPLOY-020, BR-DEPLOY-025, BR-DEPLOY-026)*
