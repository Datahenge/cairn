---
status: exploratory
owner: project
purpose: Plan B (2026-12-24) for finishing the accepted hot swap (ADR-081): W-051, the W-048 outcomes, the clear-cache boundary ruling, and live verification
---

# Plan B: Hot swap follow-through

**Written:** 2026-12-24. **Start a fresh session** with: "Read
`docs/plans/hot-swap-follow-through.md` and continue." Read `AGENTS.md` first.
Full analysis: `docs/scratch/w048-hot-swap-fork-review.md` (read it before the W-048 work).

## Goal

Finish the accepted opt-in hot swap (`ADR-081`, `BR-DEPLOY-025`): add the agreed log capture,
decide what to take from the downstream fork, and verify it on a real host.

## Settled by Brian (2026-12-24)

- `ADR-081` is accepted. The stop grace stays a constant (`STOP_GRACE_SECONDS`, 30); no
  descriptor key. A failed candidate is removed (consistent with "never roll back").
- **`W-051`:** before removal, capture the **last 100 lines** of the log of **every started
  candidate** and put them in the failure report on **stderr and the journal only**, not the
  failure webhook (the payload has no logs and they could leak secrets). The requirement is
  in `BR-DEPLOY-025`; detail is in `ADR-081`, "Decisions recorded 2026-12-24". Implement it
  **after Brian has reviewed PR #5** (Plan A), because #5 changes the same removal code.
- Proceed without the PR authors (see Plan A).

## Pending a ruling from Brian

- **May cairn run `bench clear-cache`** as a hot-swap-only step after the old backend retires?
  It would amend `ADR-022` and `BR-DATA-002` (currently only `bench migrate` is allowed). Evidence
  from Frappe v16's source (read, not run): `bench clear-cache` deletes the Redis key
  `assets_json`; running workers drop their copy on invalidation; `bench migrate` already clears
  it at its start; the default `recreate` path does not need it. Claude recommends yes, narrowly,
  with `bench execute` still forbidden. If yes, draft the amendment and have Brian read it before
  recording anything.

## Claude's recommendations (the `W-048` review; not accepted)

| # | Fork change | Recommendation |
| --- | --- | --- |
| 1 | Carry old assets | Defer; defective (retention measured from build time) |
| 2 | Drop `assets_json` | Reimplement as the one `bench clear-cache` step above, hot swap only |
| 3 | Skip migrate by fingerprint | Do not adopt on the default path (migrate costs time, not uptime; wrong skips are silent; misses `after_migrate` code) |
| 4 | 5 s grace | Fix the root cause in the recipe instead (PID 1 drops the stop signal) |
| 5 | Worker draining | Defer; the state file and its cleanup have defects |
| 6 | Realtime event | Boundary ruling needed (`bench execute`) |
| 7 | nginx pin by `sed` | Fix in the recipe's nginx template instead |

`W-048` should then be rewritten as narrower items; Brian has not agreed the review yet.

## Order of work

1. After PR #5 is reviewed (Plan A): implement `W-051` in `src/cairn/reconcile.py` (candidate
   removal near line 434), with tests against the fake compose project, then update the
   implementation index.
2. Read-only investigation of the recipe: does the frontend's PID 1 drop `SIGTERM`
   (`src/cairn/recipe/`, `main-entrypoint.sh`, the Containerfile)? Can the nginx template
   re-resolve its upstreams (a variable in `proxy_pass` with `resolver 127.0.0.11`)? Both are
   hypotheses. Report before changing anything.
3. After Brian's ruling: the `bench clear-cache` amendment, then the hot-swap step.
4. **`W-044` live verification.** Confirm on a real host that `compose up --scale <service>=2
   --no-recreate` keeps the old container, the old frontend serves throughout, and the outer
   proxy moves. The downstream fork's authors have run hot swap live (their commit messages say so); ask
   Brian whether their evidence counts or a test target is needed.

## Do not

- Merge or cherry-pick the fork's seven changes wholesale.
- Run `bench execute`, or any frappe code, from cairn.
- Put logs in the failure webhook.

## Not verified

- Nothing in the fork's code has been run. The Frappe source reading has not been confirmed on a
  live stack.
