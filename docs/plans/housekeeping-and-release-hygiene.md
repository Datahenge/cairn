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

**Do this plan first (Brian, 2026-12-24).** Brian is considering it ahead of Plans A to D
because CI would give every later change (cherry-picks, reimplementations, `W-051`, PR #6's
Containerfile change) a baseline that does not depend on a local run.

## Waiting on Brian (asked 2026-12-24)

Nothing is waiting on Brian. **Parked 2026-12-24 (Brian, low priority):** whether cairn's own
version should follow the Frappe major is now `OQ-009` in `docs/open/OPEN_QUESTIONS.md`, with
the notes. Do not change the version scheme until he reopens it.

**Settled 2026-12-24 (Brian):** the branch is **`version-16`** (`ADR-076`, reaffirmed). A draft
that would have made it `main` was rejected and deleted: users tracking `main` would silently
get a v17 tool. `origin/main` was already gone from GitHub (verified); a stale local ref was
pruned. CI triggers on `version-16`.

Pushing a branch and opening a PR are public: ask Brian again at the moment of action.

**Answered 2026-12-24 (Brian):** the origin of the `0.4.15` to `0.4.17` bump is unknown and not
worth pursuing. Commit it on its own (see item 1).

## Items

### 1. The uncommitted version bump

`pyproject.toml` and `uv.lock` show `0.4.15` to `0.4.17`, uncommitted, present from the session's
start. The last committed bump is `0.4.15` (`9f254ad`, 2026-09-29); there is no `0.4.16` commit
and no git tags. `CURRENT_CONTEXT.md` says a client's test VPS runs `0.4.12`. Brian has not
said why. **Decided 2026-12-24 (Brian):** the origin does not matter; commit the bump as its own
commit, never mixed with other work. Both files' mtimes are 2026-11-17, one second apart, which
suggests a script or `uv` wrote them (Claude's inference, not verified).

### 2. Branch topology

- GitHub's default branch is **`version-16`**, and all five PRs target it.
- There is **no `main` on GitHub** (verified 2026-12-24). The session tooling still names
  `main` as the main branch, which is misleading; use `version-16`.
- The docs branch `docs/asset-cache-and-proxy-decisions` is **10 commits ahead of
  `version-16`**. `origin` has it only up to `8a9e7f5`; the nine commits since are **local
  only, unpushed**.
- Settled: `version-16` is canonical (see above). Any change to a remote branch is public.

### 3. Getting the docs branch reviewed and merged

The branch holds the ADR and work-item renumbering, the `ADR-081` acceptance, the `W-051`
decisions, the `docs/scratch/` exemption and the `W-048` review. Opening a PR to `version-16`
is public; ask Brian first. Because every PR in the stack also edits `CHANGELOG.md`,
`OPEN_WORK.md` and the ADR README, merge order determines who resolves conflicts.

### 4. Test health and CI

- `.github/workflows/` holds only `docs.yml` (builds the user docs on a push to `version-16`).
  There is no test, lint or docs-check workflow, and the five PRs show no checks.
- The project needs Python `>=3.11`; `pyproject.toml` has a `dev` extra (`ruff`, `pytest`,
  `pytest-cov`) and the repo has a `uv.lock`.
- PR #6 reports `test_cli_build.py::test_setup_timer_requires_a_manifest_with_an_environment`
  failing on `version-16`. On the docs branch all 1069 tests passed. The test asserts on
  `result.stderr` from a Click/Typer test runner, which behaves differently across Click
  versions. **That is Claude's hypothesis, untested.** A CI run pinned to `uv.lock` would show
  whether the failure is environmental.

**Claude's recommendation (not accepted):** a small test workflow, in this order:

1. Get Brian's two answers above.
2. Put the workflow **on its own branch off `version-16`**, not on the docs branch, so it can
   land first and every later branch inherits it. It would run `ruff check src`, `pytest` and
   `ai/tools/docs_check.py` on push and pull request, installed from `uv.lock`, on Python 3.11
   and 3.13. Opening a PR to `version-16` is the first real test of the workflow.
3. Then push the docs branch and open its PR, so CI checks it too.
4. Leave branch protection (making checks required) alone for now. It is a repository setting
   that affects other people, and a separate decision for Brian.

Rationale: a public repo that others run, and a stack of 1,400-line PRs with no checks, justify
a small workflow. A larger one (coverage gates, release automation) would be out of proportion.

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

- Mix the version bump into another commit, push to `main`, or touch a remote branch without
  Brian's say.
- Name the project's servers, hosts or clients in anything public.

## First step

Confirm the branch question under "Waiting on Brian" is answered. Then, before writing the workflow, read
`.github/workflows/docs.yml` for house style (it uses `actions/checkout@v6` and
`actions/setup-python@v6`), and check the current action versions are real before copying them.
