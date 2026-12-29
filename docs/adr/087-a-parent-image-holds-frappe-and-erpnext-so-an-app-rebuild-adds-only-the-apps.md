---
status: authoritative
owner: technical
purpose: ADR-087 — cairn builds and pins a parent image holding Frappe and ERPNext, and builds the custom apps on top of it
---

# ADR-087 — A parent image holds Frappe and ERPNext, so an app rebuild adds only the apps

**Proposed:** 2026-12-26 by Claude, from Brian's idea of 2026-12-25 (build Debian, then Frappe and
ERPNext, then the custom apps on top). **Decided:** 2026-12-26: Brian accepted the five
proposals in "Decision" below. The wording of this document and the requirement `BR-BUILD-021` was
written after that acceptance and has not been read by Brian yet.

**Amended 2026-12-29 by [`ADR-088`](088-the-final-image-is-built-on-the-parent-and-the-toolchain-is-removed-in-the-step-that-uses-it.md):** the parent image stands; the final image is now formed as a continuation of it, with no copy stage, and the toolchain is removed in the step that uses it. Where this document describes the child's `builder` stage or the `backend` copy, read `ADR-088`.

**Adds:** `BR-BUILD-021`. **Amends:** `ADR-004`, in one place: its cost line ("slower first
build, absorbed by the layer cache"). **Relates to:** `BR-BUILD-007`, `-008`, `-011`, `-015`,
`-020`, `ADR-027`, `ADR-059`.

## Context

A cold build of the recipe took 2,020 s on one laptop (Podman 5.4.2, Frappe plus ERPNext
`version-16`, Chromium off): about 556 s of build steps and **1,221 s committing a layer of
8.66 GB**. With the download caches kept out of the layer (`BR-BUILD-020`) the same build took
1,403 s. One build each, not a benchmark.

The recipe builds Frappe, ERPNext and every custom app in one `bench init` step, and the hash of
all resolved commits (`BR-BUILD-007`) is an input to that step. A change to **any one** app commit
therefore reruns the Frappe clone, the installs and the asset build, and recommits the whole layer.
Frappe and ERPNext are pinned to commits and move slowly; the custom apps move often.

`ADR-004` chose `custom` over `layered` because `layered` builds `FROM frappe/base:*`, tags that
Frappe re-pushes, so one cairn commit could produce different images over time. That objection is
about a parent cairn does not control.

Prototype, 2026-12-26 (scratchpad, not in `src/`; one build each; the cache mount was warm): with
the Frappe and ERPNext image as parent, a tiny one-bundle app built in **4 s**, and Frappe's HR
app (`hrms`, `version-16`: Python dependencies, a Vue front end, requires ERPNext) built in
**265 s**, adding a 1.02 GB layer. `bench get-app` ran the new app's asset build itself, built only
that app's bundles, and left `assets.json` holding the parent's entries plus the new app's. Not
measured: Docker, `--resolve-deps`, and an app that changes what Frappe or ERPNext need.

## Decision

Brian accepted all five on 2026-12-26.

1. **A cairn-built parent image holds the base system, Frappe and ERPNext; the final image is
   built `FROM` it and adds the custom apps.** cairn builds and pins the parent itself, so the
   objection that decided `ADR-004` (a tag cairn does not control) does not apply to it. The
   strategy stays `custom` in `ADR-004`'s sense: nothing is built `FROM` upstream's tags.
2. **The parent's tag is a hash of its own inputs:** the base build arguments (Python, Debian
   base, Node, wkhtmltopdf and Chromium settings), the Frappe commit and the ERPNext commit,
   following the rules of `BR-BUILD-007` and `-008`. A change to a custom app does not change
   it.
3. **The child's `FROM` names the parent by digest, not by tag.** The same cairn inputs then build
   the same child.
4. **The parent lives on the build host only, at first.** Pushing it to the registry is a later
   step, because it brings the `BR-REG` retention and collection rules with it.
5. **When an app needs a different Frappe or ERPNext dependency set, the parent is rebuilt; it is
   never patched in place.** *(A test showed a conflict is silent, so Brian asked for a `uv pip check`
   after the apps install: `BR-BUILD-022`.)*

Brian also agreed on 2026-12-26, in answer to the three points Claude raised: the parent holds
Frappe plus the manifest's ERPNext entry if it has one, and installs before every custom app (this
rule on apps was **changed by Brian on 2026-12-27**, see below); its
local tag is `cairn-parent/<image_name>:<input hash>`, one per hash; and **a retention rule is
required**, so parents cannot consume the disk (the count, and the key in `[retention]`, are in
`BR-BUILD-021`; the default of 2 was confirmed by Brian on 2026-12-27).

**Which apps the parent holds (Brian, 2026-12-27; replaces the ERPNext rule above):** no app is
special by name. The parent holds Frappe plus the leading run of manifest apps pinned to a **tag**
(frozen by convention). The first app pinned to a branch is the break point: it and every app after
it build in the child, in manifest order, tag-pinned ones included, because the manifest is never
reordered. Pinning is an efficiency rule, not a correctness rule: the parent's hash covers the
resolved commits, so a moved ref gives a new parent, not a wrong one. A raw commit SHA is not a
supported ref (`ADR-015`; logged as `W-056`). Brian also decided on 2026-12-27: the child builds
assets once with `bench build` at the end; Docker and Podman are both supported, with any extra
Docker step documented and not designed around.

`BR-BUILD-020`'s cache mount applies to both the parent's build and the child's.

## Consequences

- An ordinary custom-app change builds in minutes (4 s to 265 s in the two prototypes) instead of
  minutes of Frappe work plus a multi-GB commit.
- A parent exists per set of inputs, so a Frappe or ERPNext bump, or a base-argument change, costs
  one full build, as today.
- `BR-BUILD-015` (the tagged `builder` stage that stops a prune from forcing a cold build) will
  be extended for the parent, which is now what a prune would destroy. The parent's own tag,
  `cairn-parent/<image_name>:<hash>` (agreed 2026-12-26), already keeps it from being untagged, so
  `BR-BUILD-015` says so and leaves its stage tag as it was (extended 2026-12-27).
- Provenance (`BR-BUILD-011`) has to record which parent a build used.
- The one extra moving part is the parent's lifecycle on the build host: it is cached state a
  maintainer can delete, which costs one full build and nothing else.

## Not decided

- Nothing from `OQ-011` remains open: Brian asked for the check on 2026-12-26 (`BR-BUILD-022`).
- Docker beyond a small test. The prototypes ran on Podman. A 2026-12-26 test on Docker 29.10.2
  showed that a locally built image can be named `FROM <name>@sha256:<digest>` there as on
  Podman. The original recipe built on Docker in 1,686 s (1,019 s exporting a 9.44 GB
  layer), so the export cost is not specific to Podman; the parent and the cache mount were not
  built there. `BR-BUILD-015` is podman only for a
  reason `ADR-027` records, so the parent must not assume that Docker keeps intermediate stages
  as images.
- Registry push of the parent (decision 4 defers it).

## Rejected alternatives

- **Build `FROM` upstream's `frappe/base:*` or an upstream ERPNext image.** `ADR-004`: mutable
  tags.
- **Split the single `RUN` inside the existing Containerfile** into Frappe, ERPNext and custom-app
  layers. Smaller reruns, but it keeps one Containerfile whose layers a prune can invalidate and
  needs `bench` to install in stages. Not measured; set aside because the parent measured well.
