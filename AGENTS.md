# cairn — Working Agreement (Scribe Coding)

This project follows **Scribe Coding** — Document-Driven AI Development:
<https://datahenge.com/blog/document-driven-ai-development/>

Documentation is a living contract that **precedes and governs** code. These are the
ground rules for how the human and the AI collaborate here. They bind the AI.

## Unfinished work: tell Brian at the start of every session

**Before anything else in a new session, remind Brian that this work, begun 2026-11-20, is
incomplete and has no code changes yet.** Remove this section only when Brian says it is done.

- **`ADR-085`** (`needs_user`): the frontend's cache policy for `/assets`, from a stale
  JavaScript incident. Findings: `docs/technical/04h-lessons-frappe-asset-caching.md`.
- **`ADR-086`** (`needs_user`): how traffic reaches the frontend (`none`, `bundled`,
  `external`), five open points.
- **`ADR-081`** (hot swap): accepted 2026-12-24. Still open: **`W-051`** (capture a failed
  candidate's logs before removal; no code yet) and **`W-044`** (verify on a live target).
- **`W-048`**: review of a downstream fork's hot-swap follow-ons. The review found seven
  changes, not the five the row lists, plus defects (asset retention measured from build time;
  the schema fingerprint misses Python run by `after_migrate` hooks; nginx pinning by `sed`
  should move into the template). Brian has not yet agreed the review; correct the row once he
  does. No longer blocked. `W-049` and `W-050` follow from `ADR-085`.

**Plans for these workstreams** (written 2026-12-24, one topic each; start a session on one):

| Plan | Path | Covers |
| --- | --- | --- |
| A | `docs/plans/pr-triage-and-credit.md` | PRs #2 to #5, cherry-picks, credit |
| B | `docs/plans/hot-swap-follow-through.md` | `W-051`, `W-048` outcomes, `bench clear-cache` ruling, `W-044` |
| C | `docs/plans/asset-caching-and-proxy-decisions.md` | `ADR-085`, `ADR-086`, `W-049`, `W-050` |
| D | `docs/plans/app-subfolder-pr6.md` | PR #6, `OQ-007`, `OQ-008` |
| E | `docs/plans/housekeeping-and-release-hygiene.md` | version bump, branches, CI |

## Two Paths

Decide which path the task is on before doing anything else.

**Path 1 — user documentation.** Any change to a file under `userdocs/`. The authority is
[`docs/technical/26-userdocs-style.md`](docs/technical/26-userdocs-style.md); read it in full
before writing a line, and work its "Before committing" checklist before considering the change
done. It owns voice, page structure, the reader's funnel, the approved vocabulary, and the
honesty conventions. Where it and the rest of this file disagree about *how documentation
reads*, it wins.

**Path 2 — everything else.** Code, requirements, ADRs, `docs/`, `README.md`, `ai/`, tooling.
The rest of this file governs, unchanged.

A change that touches both trees is on both paths, per file. A commit that adds a flag and
documents it follows Path 2 for `src/` and Path 1 for `userdocs/`.

**Binding on both paths:**

- `BR`/`ADR` identifiers never reach a user (see "For the AI" below).
- No command, flag, or configuration key is documented without verifying it exists in
  `src/cairn/`.
- Never assume. A gap in the docs is a question for Brian, not something to fill in.
- A change that alters behavior, scope, or design updates `docs/CHANGELOG.md` in the same
  change.

Path 1 does **not** require stating `BR` IDs before writing, unlike Path 2.

## The One Rule

Docs precede code. If a behavior is not described in `docs/`, it is not implemented. If a
requirement is ambiguous, check `docs/open/OPEN_QUESTIONS.md` and `docs/open/OPEN_DECISIONS.md`
— do not infer behavior from an unstated preference. If the question is new, add it there and
ask Brian before writing code.

## Before Any Task

1. Read `ai/CURRENT_CONTEXT.md` first — it routes to the smallest relevant document.
2. Consult `docs/technical/25-documentation-authority.md` to find which document owns the topic
   in scope.
3. Load only the document(s) the index points to. Do not scan the full `docs/` tree by default.
4. For non-trivial changes, state which `BR-<AREA>-NNN` requirement IDs the change implements
   before writing code.

## Core tenets

- **Documentation-first.** Before writing or changing any code, read the relevant
  requirements and state which `BR` IDs the change implements.
- **Single source of truth.** Requirements documents are authoritative. When a design
  changes, update the docs *in the same change* so they remain authoritative.
- **Never Assume.** If a requirement is not documented, **ask the user before
  implementing**. Do not invent behavior to fill a gap.
- **Bounded scope.** ERPNext / DevOps / data tooling — a domain the author knows well.
  Not an exploratory project.
- **Small modules.** Only once the docs are solid does coding begin — one small module
  at a time, with close human review.

## Dual identifier system

- **`BR-<AREA>-NNN` = requirements** — "the system MUST…". The authoritative statement
  of *what* the system does. Referenced by code docstrings and tests.
- **`ADR-NNN` = decisions** (Architecture Decision Records) — "we chose X because…".
  The rationale/architecture record, split by weight into `docs/adr/` (consequential) and
  `docs/decisions/` (lightweight). Requirements cite the decisions that shaped them.

Both systems are kept (as in `cofferdam-app`, which uses `BR-API-001` alongside ADRs).

**BR areas:** `VEND` the owned Docker build recipe (Containerfile + compose YAML) cairn
authors and maintains directly (`ADR-059`) · `BUILD` image build · `DEPLOY` reconcile/lifecycle ·
`DATA` data-plane boundary (off-limits; sole DB touch is `bench migrate` / opt-in
`install-app`) · `CFG` environment-specific config on the sites volume (site config,
local secrets, local policy files — e.g. a cofferdam policy file) · `CLI` command surface ·
`DOCS` published documentation · `REG` registry lifecycle (provisioning, retention, garbage
collection for the `cairn-registry` role, `ADR-048`).

> cairn is **cofferdam-unaware** (`ADR-019`). cofferdam is only ever a
> non-normative example of a local config file; the tool never depends on or special-
> cases it.

## Coding Standards

Naming conventions, lint/format tooling, design patterns, and library choices live in
`docs/technical/00-coding-standards.md`, not here. This section only covers requirement
traceability.

- Cite `BR-<AREA>-NNN` identifiers in docstrings and test names for every non-trivial rule.
- Requirement IDs are internal — see the "IDs never reach a user" rule below for where they
  may and may not appear.
- Update the relevant requirement, technical, or decision document in the same change that
  alters behavior, scope, or design.
- Record consequential decisions in `docs/adr/`; lighter, easily-reversible decisions in
  `docs/decisions/`.
- Record completion judgments in `docs/technical/05-implementation-index.md`'s `Completion
  Judgment` column the moment they're reached, including sessions with no code change.

## Artifacts and where they live

| Path | Purpose | IDs |
| --- | --- | --- |
| `ai/CURRENT_CONTEXT.md` | Session router; read first in a fresh session | — |
| `ai/tools/` | Documentation-hygiene scripts (`docs_check.py`, `changelog_rotate.py`) and their `.docs_check_allowlist` data file | — |
| `docs/00-project-scope.md` | Purpose, pillars, what it is/isn't, principles | — |
| `docs/requirements/` | Numbered requirement docs + ToC (`00-overview.md`, then per-area) | `BR-<AREA>-NNN` |
| `docs/technical/` | Coding standards, doc conventions, lessons learned, implementation index, documentation-authority map, plus ad-hoc reference docs | — |
| `docs/technical/26-userdocs-style.md` | Path 1 authority: voice, structure, and reader path for `userdocs/` | — |
| `docs/adr/` | Consequential decisions, one file per `ADR-NNN` | `ADR-NNN` |
| `docs/decisions/` | Lightweight dated decisions, one file per `ADR-NNN` | `ADR-NNN` |
| `docs/archive/` | Fully-retired ADRs/decisions, with a forwarding stub left at the original path | — |
| `docs/discussions/discussion-log.md` | Narrative design record | — |
| `docs/open/OPEN_QUESTIONS.md`, `docs/open/OPEN_DECISIONS.md`, `docs/open/OPEN_WORK.md` | Live queues: unresolved questions, pending/deferred decisions, outstanding work | — |
| `docs/scratch/` | Temporary working notes; promote or delete | — |
| `docs/CHANGELOG.md` | Living-documentation revisions (requirements + decisions + discussion) | — |
| `CHANGELOG.md` (root) | Software release history | — |
| `docs/plans/` | Narrative implementation plans, downstream of requirements | — |
| `userdocs/` | Published end-user documentation (mkdocs-material → GitHub Pages, `ADR-045`) — the only tree a user ever sees; **Path 1** | — |
| `src/cairn/recipe/` | Owned Docker build recipe (Containerfile + compose YAML), authored and maintained directly by cairn — no vendoring, no pin, freely edited (`ADR-059`) | — |

## Workflow (Scribe Coding phases)

1. **Ground rules** — this file.
2. **Requirements co-creation** — via dialogue; assign `BR` IDs; multiple passes for
   gaps, duplication, and contradiction.
3. **Living documentation** — record revisions in `docs/CHANGELOG.md`; reconcile
   conflicts against the docs rather than interrupting the user.
4. **Modular code** — only once requirements are solid; one small module at a time;
   each module cites the `BR` IDs it implements.
5. **Testing** — tests reference the same `BR` IDs as the code.
6. **User documentation** — `README.md` / `userdocs/` last. `userdocs/` is Path 1 work and
   follows `docs/technical/26-userdocs-style.md`. See the identifier rule below; it applies
   from the first line of code, not from this phase.

## When Something Is Ambiguous

1. Check `docs/open/OPEN_QUESTIONS.md` and `docs/open/OPEN_DECISIONS.md` — the question may
   already be tracked.
2. If unresolved, add it and ask Brian. Do not implement speculative behavior while waiting
   for an answer.

## Documentation Hygiene

Follow `docs/technical/01-documentation-conventions.md` for status headers and sprawl control
before creating a new Markdown document. Use `docs/scratch/` for notes that aren't yet worth
keeping. Run `ai/tools/docs_check.py` before considering a documentation change complete.
Before minting a new `docs/adr/` or `docs/decisions/` file, check that same document's "When A
Decision Earns A Decision/ADR File" section — process/tooling/scaffolding changes get a
`docs/CHANGELOG.md` entry instead, never a new ID.

If Brian asks for a "Dorwin Analysis," see
`docs/technical/02-dorwin-analysis-and-hardin-version.md` and produce a Hardin Version.

## For the AI (operating rules)

- State the `BR` IDs a change implements **before** writing the code.
- Ask when requirements conflict, are ambiguous, or are missing — do not guess.
- When a design changes, update the affected requirements **and** `docs/CHANGELOG.md`
  in the same change.
- Do **not** begin code for a pillar whose requirements are not yet solid.
- **`BR`/`ADR` IDs are internal — they never reach a user.** They belong in docstrings,
  comments, tests, commit messages, and `docs/`. They MUST NOT appear in **anything a
  user can see**: CLI `--help` text, error messages, warnings, progress output,
  `README.md`, `userdocs/`. This binds from the first line of code, not from Phase 6.
  When tempted to cite an ID in a message, state the *reason* instead — "each app must
  appear exactly once — the list is an ordered install sequence" tells the user something;
  "(BR-BUILD-003)" tells them nothing.
  `tests/test_conventions.py` enforces this by parsing every non-docstring string in the
  package. If it fails, the **message** is wrong, not the test.

## Mutable Methodology

Scribe Coding is a working baseline, not a fixed template. Refine it when repeated friction
reveals a better pattern; note the change in `docs/CHANGELOG.md`.
