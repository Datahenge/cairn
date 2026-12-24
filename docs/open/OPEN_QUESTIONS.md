---
status: active
owner: project
purpose: Unresolved discovery and validation questions that need the user's answer before requirements can be finalized.
---

# Open Questions

Do not infer answers to these from general knowledge or unstated preference. Ask Brian.

## Status Values

| Status | Meaning |
| --- | --- |
| `open` | Question is unanswered. |
| `resolved` | Answered; the answer has been moved into the relevant requirement document. |

## Queue

| ID | Status | Question | Context | Answer |
|---|---|---|---|---|

| `OQ-009` | `open` | Should cairn's own version number follow the Frappe major it targets (for example `16.x.y` on `version-16`), instead of `0.4.x`? **Low priority; parked by Brian 2026-12-24.** | Raised by Brian so a PyPI version shows the target. Claude's notes, unconfirmed: it matches Frappe-ecosystem apps (ERPNext `15.x` on `version-15`), but a major number does not stop `pipx upgrade` from installing a v17 tool, so users would still need a documented pin (`datahenge-cairn<17`) or a separate package line; cairn's own breaking changes would have to ship as minor releases; PyPI versions cannot be reused; and the root `CHANGELOG.md` says release tracking starts at `1.0.0`. The protection that matters is the branch name (`ADR-076`). Revisit before the first release that targets a new major, at the latest | |

`OQ-004`, `OQ-005`, and `OQ-006` were resolved and removed 2026-09-29, the day they were raised.
All three concerned build-machine retention, and their answers are authoritative elsewhere:
`OQ-004` (how the manifest reaches the image without an environment name) in `ADR-079` and
`BR-BUILD-011`; `OQ-005` (images predating the labels) in `BR-CLI-018`'s legacy exemption; and
`OQ-006` (the `require_pushed` default) in `BR-CFG-016`. `docs/CHANGELOG.md` carries the dated
narrative for each.

`OQ-001`, `OQ-002`, and `OQ-003` were resolved and removed 2026-08-06 — their answers are fully
captured in `ADR-061`, `ADR-065`, and `ADR-067` respectively, the requirement docs those ADRs
amended, and `docs/CHANGELOG.md`'s dated entries; nothing here would add information not already
authoritative elsewhere.

Unresolved architectural questions that already have a recorded lean live in
`docs/open/OPEN_DECISIONS.md` instead — this file is for questions that don't yet have one.

Resolved questions should move their answer into the relevant requirement document and be
noted in `docs/CHANGELOG.md`, then marked `resolved` here (or removed if no longer useful to
retain).
