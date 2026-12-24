---
status: exploratory
owner: project
purpose: Plan E (2026-12-24) for repository housekeeping: the uncommitted version bump, branch topology, pushing the docs branch, CI and test health
---

# Plan E: Housekeeping and release hygiene

**Written:** 2026-12-24. **Start a fresh session** with: "Read
`docs/plans/housekeeping-and-release-hygiene.md` and continue." Read `AGENTS.md` first.

## Goal

Clear the loose ends that the 2026-12-24 session found, none of which belongs to a specific
feature. Most need a decision from Brian before action; several are public.

## Items

### 1. The uncommitted version bump

`pyproject.toml` and `uv.lock` show `0.4.15` to `0.4.17`, uncommitted, present from the session's
start. The last committed bump is `0.4.15` (`9f254ad`, 2026-09-29); there is no `0.4.16` commit
and no git tags. `CURRENT_CONTEXT.md` says a client's test VPS runs `0.4.12`. Brian has not
said why. **Never commit it with other work** until he says. Ask: where did it come from, and
was `0.4.16` or `0.4.17` ever released?

### 2. Branch topology

- GitHub's default branch is **`version-16`**, and all five PRs target it.
- `main` is **75 commits behind** `version-16` and last changed 2026-08-05. The session tooling
  names `main` as the main branch, which is misleading.
- The docs branch `docs/asset-cache-and-proxy-decisions` is **10 commits ahead of
  `version-16`**. `origin` has it only up to `8a9e7f5`; the nine commits since are **local
  only, unpushed**.
- Open for Brian: which branch is canonical, and whether `main` should be brought forward or
  retired. Any change to a remote branch is public.

### 3. Getting the docs branch reviewed and merged

The branch holds the ADR and work-item renumbering, the `ADR-081` acceptance, the `W-051`
decisions, the `docs/scratch/` exemption and the `W-048` review. Opening a PR to `version-16`
is public; ask Brian first. Because every PR in the stack also edits `CHANGELOG.md`,
`OPEN_WORK.md` and the ADR README, merge order determines who resolves conflicts.

### 4. Test health and CI

- `.github/workflows/` holds only `docs.yml`. There is no test, lint or docs-check workflow, and
  the five PRs have no checks.
- PR #6 reports `test_cli_build.py::test_setup_timer_requires_a_manifest_with_an_environment`
  failing on `version-16`. On the docs branch all 1069 tests passed. Find out whether that
  test depends on the environment (a timer, systemd, a path) or on the branch.
- Claude's recommendation (not accepted): add a small workflow running `pytest`, `ruff check
  src` and `ai/tools/docs_check.py`, because other people run this code and a stack of
  1,400-line PRs had no checks. The decision is Brian's (rigor should match the blast radius).

### 5. Numbering clashes between the PRs

PRs #2 and #6 both add `W-045`; #2 to #5 add `W-045` to `W-047` and `ADR-082` to `084`. We
renumbered our own. If we take their work, keep their numbers; for the clash between #2 and #6,
whichever lands second needs a free number.

### 6. The reminder section in `AGENTS.md`

"Unfinished work: tell Brian at the start of every session" stays until Brian says the work is
done. Update its bullets as each plan finishes.

## Done already (2026-12-24)

- `docs/scratch/` exempted from the word limit and link checks (`d086658`); the foundation
  project's own `docs_check.py` was left alone because it is a separate tool.
- `docs/requirements/03-deploy.md` word limit raised to 3625.

## Do not

- Commit the version bump, push to `main`, or touch a remote branch without Brian's say.
- Name the project's servers, hosts or clients in anything public.

## First step

Ask Brian about items 1 and 2 (the bump and the canonical branch). They are quick to answer and
every other item depends on them.
