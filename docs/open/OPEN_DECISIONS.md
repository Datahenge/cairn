---
status: active
owner: project
purpose: Central queue for decisions that need explicit user approval before becoming durable project behavior.
---

# Open Decisions

## Status Values

| Status | Meaning |
| --- | --- |
| `needs_user` | Waiting on Brian's explicit choice. |
| `approved` | Decided; not yet promoted into a permanent record. |
| `rejected` | Considered and declined. |
| `deferred` | Acknowledged and tracked, but deliberately not acted on until a named trigger condition. |
| `implemented` | Approved and reflected in a permanent record + code. |

Once approved and implemented, a decision is promoted into a numbered record in
[../adr/](../adr/) or [../decisions/](../decisions/), carrying this ID forward so a
citation made while it was open still resolves. Do not treat chat-only approval as durable
unless it is also reflected here, in a `decisions/` record, or in an ADR.

The full analysis behind each row below already exists as a complete, `status: exploratory`
file in `docs/adr/` (not condensed here) — these rows exist for live-tracking visibility only.

## Queue

| ID | Status | Area | Decision needed | Recommendation / trigger | Full record |
|---|---|---|---|---|---|
| `ADR-081` | `implemented` | `DEPLOY` | Nothing outstanding on the decision. Accepted 2026-12-24 with all three open points answered (a few seconds of mixed versions is acceptable; the stop grace stays a constant; a failed candidate is removed after its logs are captured) | Code merged upstream 2026-11-17 but not verified on a live target (`W-044`); log capture is `W-051`. Default strategy stays `recreate` | [../adr/081-hot-swap-migrates-first-then-replaces-the-web-tier-side-by-side.md](../adr/081-hot-swap-migrates-first-then-replaces-the-web-tier-side-by-side.md) |
| `ADR-082` | `in_progress` | `DEPLOY` | Nothing outstanding on the decision. Accepted 2026-12-24 (Brian ruled out a shared prefix, chose `reconcile result` as the term, and deferred the webhook question). Implementation in progress | Proposed by a contributor 2026-11-24 (PR #2) with code and unit tests; prints nothing new until a pass converges, and probes nothing until `[probe] url` is set | [../adr/082-every-converge-ends-with-a-reconcile-result.md](../adr/082-every-converge-ends-with-a-reconcile-result.md) |
| `ADR-083` | `in_progress` | `DEPLOY` | Nothing outstanding on the decision. Accepted 2026-12-25. Implementation in progress | Proposed by a contributor 2026-11-24 (PR #3). Changes nothing for a pass that succeeds | [../adr/083-a-failed-digest-is-retried-with-back-off-not-every-pass.md](../adr/083-a-failed-digest-is-retried-with-back-off-not-every-pass.md) |
| `ADR-084` | `in_progress` | `DEPLOY` | Nothing outstanding on the decision. Accepted 2026-12-25 with its five open points settled. Implementation in progress | Reworked from a contributor's larger proposal (PR #4). The premise (fixtures dominate the migrate) is not measured; Brian chose to proceed (`W-055`) | [../adr/084-a-migrate-skips-the-fixture-sync-when-no-fixture-file-changed.md](../adr/084-a-migrate-skips-the-fixture-sync-when-no-fixture-file-changed.md) |
| `ADR-085` | `needs_user` | `VEND` | Whether the recipe's frontend sends an explicit cache policy for `/assets` (`immutable` for hashed bundles, `no-cache` for everything else); the default; whether to offer an opt-out variable | Recommendation (not accepted): adopt, with the new policy as the default. Raised 2026-11-20 after a client's users kept running old plain-path form scripts for hours behind Cloudflare | [../adr/085-the-frontend-states-a-cache-policy-for-assets.md](../adr/085-the-frontend-states-a-cache-policy-for-assets.md) |
| `ADR-086` | `needs_user` | `DEPLOY` / `CFG` | How traffic reaches the frontend: no proxy (HTTP only, no hot swap), cairn's bundled Traefik, or the operator's own proxy on a shared Docker network; the setting's name and home; snippets and `doctor` checks for `external` | Recommendation (not accepted): one setting with values `none`, `bundled`, `external`. Raised 2026-11-20 from Brian's cases: ERPNext alone on 443 with or without hot swap, or sharing 443 with other applications | [../adr/086-how-traffic-reaches-the-frontend.md](../adr/086-how-traffic-reaches-the-frontend.md) |
| `ADR-044` | `deferred` | `BUILD` | Whether to add a local git mirror for private-app reachability, replacing the PAT-based auth `BR-BUILD-016` already ships | Deferred — revisit only if PAT-based auth proves insufficient for a client | [../adr/044-local-git-mirror-for-private-app-reachability-not-a-revival-of.md](../adr/044-local-git-mirror-for-private-app-reachability-not-a-revival-of.md) |
| `ADR-071` | `deferred` | `CLI` | Whether `cairn-build doctor --all` (`ADR-070`) should extend beyond the build-timer check to a full per-manifest audit of `config` and `github reachability` too | Deferred at Brian's request 2026-08-06 — ship the narrower, timer-only `--all` first; revisit once it's proven out, doing the `check_config` split and the `check_known_manifests` silent-parse-failure fix together rather than as a side effect. **2026-09-29:** the narrow `--all` has shipped (`cli_build.py`, scoping the build-timer check only, `ADR-070`), so the condition is no longer "ship it first" but "is it proven out?" — a judgment for Brian. Note `W-013`'s open item is `doctor`'s known-manifests listing being unexercised live, which is evidence this deferral is waiting on | [../adr/071-doctor-all-flag-extended-to-config-and-github-reachability.md](../adr/071-doctor-all-flag-extended-to-config-and-github-reachability.md) |
| `ADR-073` | `implemented` | `DEPLOY` / `CLI` | **Nothing outstanding.** Direction approved 2026-08-18 (candidate (b) — cairn offers its own verbs and a human never runs `docker compose` directly; (a) rejected, `W-037`), fully specified the same day, and implemented under `W-035` (`done`) | Both sub-questions were answered 2026-08-18 in the ADR itself: the hold **is** durable at `/etc/cairn/hold` (a host rebooting mid-maintenance must stay down), with `doctor` reporting a live hold on every run as the required counterweight (`BR-CLI-020`); and the `.env` collision with `BR-DEPLOY-011` is moot, candidate (a) having been rejected. **This row went stale 2026-08-18 and was reconciled against the ADR 2026-09-29** — it had still been advertising both as needing Brian, and was read back to him as outstanding | [../adr/073-target-stack-lifecycle-and-a-maintenance-state.md](../adr/073-target-stack-lifecycle-and-a-maintenance-state.md) |
| `DOCS-02` | `deferred` | `DOCS` | Whether to rename `docs/CHANGELOG.md` — its content (documentation/decision revision history) doesn't match what "changelog" conventionally means (software release notes, which the root `CHANGELOG.md` already covers); a name like `DOC_CHANGELOG.md`/`REVISIONS.md` would be more accurate | Recommended: don't diverge cairn alone — cairn's own "Deviations From The Canonical Scribe Coding Template" note implies the `brian-pond/scribe_coding` reference scaffold already uses this same name for its narrower version, so change it there first (if at all) and propagate, rather than creating a new inconsistency against Brian's own methodology. Deferred at Brian's request 2026-08-06; revisit when he returns to it | No exploratory `docs/adr/` file — per `docs/technical/01-documentation-conventions.md`'s "When A Decision Earns A Decision/ADR File," this is a documentation-process question, not a product decision, so it doesn't get a permanent numbered record even once resolved — just a `docs/CHANGELOG.md` entry (or, if it changes the *canonical* scaffold, whatever that repo's own convention is) |

`ADR-020` and `ADR-021` were resolved 2026-08-05 by `ADR-059` (cairn owns its Docker build
recipe outright; the ventwig pin and the fork question are both moot) and removed from this
queue — see [../adr/059-cairn-owns-its-docker-build-recipe-frappe-docker-vendoring-retired.md](../adr/059-cairn-owns-its-docker-build-recipe-frappe-docker-vendoring-retired.md).
