---
status: exploratory
owner: project
purpose: Plan D (2026-12-24) for reviewing PR #6, which installs a Frappe app from a repository subfolder (proposed BR-BUILD-020)
---

# Plan D: Install an app from a repository subfolder (PR #6)

**Written:** 2026-12-24. **Start a fresh session** with: "Read
`docs/plans/app-subfolder-pr6.md` and continue." Read `AGENTS.md` first.

## Goal

Decide whether official cairn supports an `[[cairn.apps]]` entry whose app lives in a subfolder
of a git repository (a monorepo), and if so, in what shape.

## The proposal

PR #6 by Joey Jooste, from a downstream fork. Independent of PRs #2 to #5. 25 files,
+583 -133. Proposed as `BR-BUILD-020`. Example entry (names changed from the PR's):

```toml
[[cairn.apps]]
name = "myapp"
url = "https://github.com/example-org/erp-customizations"
ref = "main"
subdir = "apps/myapp"
```

Mechanism, per the PR description (not yet read in the diff): `config.py` validates `subdir`
(relative, `/`-separated, no `.` or `..`); `appsjson.py` emits it only when set (existing
output unchanged, byte for byte); a new stdlib script,
`src/cairn/recipe/resources/stage_subdir_apps.py`, runs before `bench init`, clones the repo at
`ref`, copies the folder out, commits it as a local repository, and rewrites `apps.json` to
point at it; `subdir` enters `CACHE_BUST`, the input hash and the `apps` label.

## Open questions the PR raises (in `docs/open/OPEN_QUESTIONS.md` on its branch)

- **`OQ-007`:** should the hash follow only the folder's content, so a commit elsewhere in the
  repository does not rebuild the image? It would need a tree-only fetch and
  `git rev-parse <commit>:<subdir>` (one fetch per build and per `assign-tag`). The PR hashes
  the whole commit for now, because `git ls-remote` cannot see inside a folder.
- **`OQ-008`:** is `subdir` the right key name (`path` and `subdirectory` are alternatives), and
  should bench's app folder take the last part of the path or the manifest `name`?

## Why this deserves a careful review

- It edits cairn's own Containerfile and adds a build-time script that handles
  **token-bearing URLs**. The PR says the rewritten `apps.json` lives in `/tmp/cairn-apps` and is
  deleted in the same `RUN`, and the token never reaches git's command line. Verify both in the
  diff, not from the description.
- It changes a cache key and a provenance label. Without `subdir`, the PR says all three are
  unchanged, so existing images are not renamed. Verify that with a test.
- Real image build: **not run** by the author ("No container engine was available", `W-045` on
  their branch). Podman is available on this laptop; building is a decision for a session
  (it needs a manifest and network access).

## Claude's recommendations (not accepted)

1. Settle `OQ-008` (the key name) before anything else. It is a one-line choice, and renaming
   later breaks manifests.
2. The monorepo case is common in ERPNext, so the feature fits the broad audience. The review
   should test the security points above first.
3. If accepted, cherry-pick or reimplement with the author credited (see Plan A). The PR is on
   its own branch, so it can land independently of the hot-swap stack.
4. Their `W-045` clashes with PR #2's `W-045`. Whichever lands, give it a free number
   (ours already use `W-048` to `W-051`).

## First step

Read the PR's diff for `src/cairn/recipe/resources/stage_subdir_apps.py` and the Containerfile
change, and report on the token handling. Then read the `BR-BUILD-020` text and the two open
questions, and bring `OQ-008` to Brian first.

## Known issue to check

The PR reports one failing test on `version-16`:
`tests/test_cli_build.py::test_setup_timer_requires_a_manifest_with_an_environment`. On the
docs branch the full suite passed (1069 tests, 2026-12-24). See Plan E.

## Not verified

- The diff itself. This plan rests on the PR description.
- Any real build.
