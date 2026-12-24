---
status: exploratory
owner: project
purpose: Plan C (2026-12-24) for deciding ADR-085 (cache policy for /assets) and ADR-086 (how traffic reaches the frontend), and the work items that follow
---

# Plan C: Asset caching and proxy decisions

**Written:** 2026-12-24. **Start a fresh session** with: "Read
`docs/plans/asset-caching-and-proxy-decisions.md` and continue." Read `AGENTS.md` first.
This is the work begun 2026-11-20 and still without code.

## Goal

Get Brian's decisions on `ADR-085` and `ADR-086`, then record them, so `W-049` and `W-050`
and any code can follow. These two are decisions, not coding tasks: no code until Brian
rules (the One Rule in `AGENTS.md`).

## Background

A client's users ran stale plain-path form scripts for hours behind Cloudflare, because the
recipe's frontend sends no `Cache-Control` for `/assets`. Findings:
`docs/technical/04h-lessons-frappe-asset-caching.md`. These two ADRs were renumbered from `082`
and `083` on 2026-12-24 to avoid a clash with open pull requests; history may use either number.

## Open points (read from the ADRs, not summarized from memory)

**`ADR-085`** (`docs/adr/085-the-frontend-states-a-cache-policy-for-assets.md`):
1. Accept the policy, and is the default the new policy (the ADR's recommendation, not
   accepted) or today's behaviour?
2. The name and values of an opt-out variable, or no opt-out.
3. Whether user docs state what a CDN in front must do, once `W-050` is verified.

**`ADR-086`** (`docs/adr/086-how-traffic-reaches-the-frontend.md`):
1. Accept the three values `none`, `bundled`, `external`, and their names?
2. Where the setting lives: target descriptor (per host) or manifest (per environment)?
3. For `bundled`, keep the inherited Traefik or another proxy?
4. Which proxies get a printed snippet first?
5. How `doctor` treats a compose file that disagrees: report only, or refuse hot swap?

## Related work items

- `W-049` (deferred): an incremental `cairn-build` mode that runs `bench build --app` for apps
  whose `public/` changed. Not a requirement yet.
- `W-050` (blocked on `ADR-085`): verify how Cloudflare treats an origin `Cache-Control` on a
  live target, then document it in `userdocs/` (a Path 1 task: read
  `docs/technical/26-userdocs-style.md` in full first). Needs a Cloudflare-fronted host, which
  a client has.
- The `assets_json` problem in Plan B is a **different** issue (a server-side Redis key, not a
  browser or CDN cache). Do not merge the two.

## Claude's recommendations (the ADRs' own; not accepted)

- `ADR-085`: adopt, with `immutable` for hashed bundles and `no-cache` for other `/assets` as the
  default. The ADR recommends this; re-read its "Alternatives weighed" before agreeing.
- `ADR-086`: one setting with three values. The ADR says Brian has not ruled on its alternatives.

## First step

Walk Brian through `ADR-085` first (it has three points and a clear user pain), one question
at a time, giving the ADR's recommendation for each, and wait for each answer. Record answers
in the ADR and `docs/open/OPEN_DECISIONS.md` as they come, labelling anything not confirmed.
Then `ADR-086`. Keep the number of open questions in one message small.

## Do not

- Write code for either ADR before Brian rules.
- Record a recommendation as settled.
- Let BR or ADR numbers reach `userdocs/` or any user-visible text.

## Not verified

- The Cloudflare behaviour the ADR depends on (`W-050`).
- That the two ADRs still read as I last saw them: this plan summarizes only their open-point
  headings.
