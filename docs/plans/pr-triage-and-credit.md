---
status: exploratory
owner: project
purpose: Plan A (2026-12-24) for sorting the open pull requests from the downstream fork, taking what belongs in cairn, and crediting the authors
---

# Plan A: Pull request triage and credit

**Written:** 2026-12-24. **Start a fresh session on this plan** with: "Read
`docs/plans/pr-triage-and-credit.md` and continue." Read `AGENTS.md` (the unfinished-work
reminder) first, as always.

## Goal

Decide, one change at a time, what from PRs #2 to #5 enters official cairn, reimplementing
where needed, with the authors credited. The authors are away for several weeks, so cairn
proceeds on its own.

## Settled by Brian (2026-12-24)

- Proceed without the authors. Closing their PRs, and reimplementing some of their work
  ourselves, is acceptable. Credit them in code, docs and releases.
- Brian is the maintainer and the test for every change is: does it serve the broadest ERPNext
  audience and respect cairn's invariants (`ADR-022` data-plane boundary, `ADR-026`
  statelessness, `BR-DEPLOY-016` migrate after every image enable)? A change that fails the
  test can stay in the downstream fork.
- Our own ADRs and work items were renumbered so the PRs' numbers stand: `ADR-082` to `084`
  (deploy record, back-off, migrate-only-what-changed) belong to them; ours are `ADR-085`,
  `ADR-086`, `W-048` to `W-051`.

## The facts

| PR | Author | Title | Own commit |
| --- | --- | --- | --- |
| #2 | Jack O'Regan Kenny (and Joey Jooste for 4 earlier commits) | End every converge with a deploy record | `eea9007` |
| #3 | Jack O'Regan Kenny | Back off before retrying a failed digest | on top of #2 |
| #4 | Jack O'Regan Kenny | Migrate only what changed in a hot swap | on top of #3 |
| #5 | Jack O'Regan Kenny | Remove old containers' anonymous volumes | `379e8e4` |

- **The stack is not what its titles say.** PR #2's tip already contains four commits by Joey
  Jooste holding the seven fork changes in `docs/scratch/w048-hot-swap-fork-review.md`. Merging
  #2 would adopt all seven. Do not merge any of #2 to #5 as they stand.
- PR #6 (subfolder apps) is independent and has its own plan (Plan D).
- All five PRs target `version-16`. None has reviews, comments or CI checks.
- The fetched PR heads exist locally as `refs/remotes/pr/2` to `pr/6`. If missing, refetch
  with `git fetch origin pull/<n>/head:refs/remotes/pr/<n>`. Authors' emails are in git
  history; do not copy them into any document.

## Claude's recommendations (not accepted)

1. **Order.** (a) Review PR #5's one commit and cherry-pick it, which preserves authorship.
   Check it against the `W-051` work in Plan B first. (b) Read `eea9007` (the deploy record)
   as a change on its own, and decide whether it is general enough. (c) Same for the back-off
   commit in #3. (d) Treat #4 (migrate skip) per Plan B and the review: recommend against on
   the default path.
2. **Do not close the PRs yet.** Close each one when its replacement lands, with a thank-you
   and a link. Closing is public, so ask Brian per PR.
3. **Credit three ways.** Cherry-pick where we take a commit unchanged; a `Co-Authored-By`
   trailer where we reimplement from their idea; a "proposed by" line in the changelog and ADR.
   This repo's licence is MIT (`Datahenge LLC`).
4. **Use `/code-review high`** on each commit under consideration. Do not use the `max` or
   `ultra` levels unless Brian asks.
5. **Each change needs its own requirement and ADR** before code. The PRs already supply drafts
   (`BR-DEPLOY-026`, `-027`, `-028`; `ADR-082`, `-083`, `-084`); review them, do not rubber-stamp.

## First step

Read `git show 379e8e4` (small), then the `docker rm` code in `src/cairn/reconcile.py` (around
line 434) to see where it meets `W-051`. Report whether it is safe to cherry-pick onto
`version-16` and what it conflicts with.

## Not verified

- Whether `eea9007` and the back-off commit apply cleanly without the four fork commits
  beneath them. They were written on top of those and may not.
- Whether the PRs' draft requirements agree with each other.
