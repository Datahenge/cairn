---
status: authoritative
owner: technical
purpose: Measured findings on where an image build's time goes, what keeping download caches out of the layer saves, and how a parent image performs; the evidence behind BR-BUILD-020, BR-BUILD-021 and ADR-087.
---

# Lessons: where an image build's time goes

Evidence for `BR-BUILD-020`, `BR-BUILD-021` and `ADR-087`. Every figure is **one build on one
laptop** (8 cores, a busy disk: I/O pressure 40 to 50% during the builds), not a benchmark. Podman
5.4.2 unless a row says Docker 29.10.2 (containerd image store, BuildKit 0.35.2). Frappe and ERPNext
`version-16`, Chromium off, 2026-12-25 and 2026-12-26.

_Last updated: 2026-12-26._

## Where the time goes (the original recipe)

| Phase | Podman | Docker |
| --- | ---: | ---: |
| `base` stage | 115 s | 72 s |
| `builder` apt layer | 84 s | 65 s |
| `bench init` step (clone, installs, asset build) | 556 s | 521 s |
| Committing or exporting the layer | 1,221 s | 511 s |
| Unpacking into the local image store | none | 507 s |
| **Total** | **2,020 s** | **1,686 s** |

The step's layer is 8.66 GB (Podman) or 9.44 GB (Docker; the tools may count bytes differently).
**The layer commit is the largest phase on both engines**, longer than every build step together. A
guess that BuildKit would avoid it was wrong. The unpacking half is specific to loading a result into
Docker's local image store; a build that pushes straight to a registry was not measured.

## What is in the layer

The step wrote 345,975 files and 9,193 MB. `~/.cache/yarn` held 4,354 MB (126,939 files) and
`~/.cache/uv` about 1,216 MB. **About 5.6 GB, 60%, was download caches the final image never uses**
(its `backend` stage copies only `/home/frappe/frappe-bench`, 4,167 MB). The `.git` directories were
small (28 MB and 23 MB).

## Keeping the caches out: a cache mount on `~/.cache`

| | Caches in the layer | Cache mount, cold | Cache mount, warm rebuild |
| --- | ---: | ---: | ---: |
| Layer | 8.66 GB | 3.91 GB | 3.91 GB |
| Layer commit | 1,221 s | 623 s | 465 s |
| Whole build | 2,020 s | 1,403 s | 879 s |

The warm rebuild changed only `CACHE_BUST`. The mount's contents live on the build host, outside any
image (7 GB after these tests).

- **Docker, small test:** `uid` and `gid` are accepted, the mount is owned by that user, its
  contents persist into the next build, and none enters the image (a 20.5 kB layer beside a 200 MB
  file). The cached recipe was not built on Docker.
- **Podman keys a cache mount by its target path**, so every build on the host using `~/.cache`
  shares one directory unless the mount carries an `id`. A test that wrote into it was visible to the
  real builds.

## A parent image: what an app rebuild then costs

Built `FROM` the Frappe and ERPNext image of the cached build, with the same cache mount (warm):

| App | Whole build | New layer |
| --- | ---: | ---: |
| One-bundle test app, no dependencies | 4 s | 2.46 MB |
| Frappe's HR app (Python dependencies, a Vue front end) | 265 s | 1.02 GB |
| A private app (about 2,000 files, three Python dependencies, plain JS, no bundles) | 14 s (17 s after a one-line change) | 99.8 MB |

`bench get-app` ran the new app's asset build itself, built only that app's bundles, and left the
parent's entries in `sites/assets/assets.json`. A full cold build of the same Frappe and ERPNext
parent takes 1,403 s. The cache mount was warm, so a cold cache would make the installs slower.

- **A dependency conflict is silent.** A test app pinning `Werkzeug==2.3.8` (Frappe needs 3.1.9)
  built with `bench get-app` exiting 0; uv replaced Werkzeug in the parent's environment, and
  `import frappe` still worked. Only `uv pip check` reported it: "`frappe` requires
  `werkzeug==3.1.9`, but `2.3.8` is installed" (exit 1). On the clean Frappe plus ERPNext
  environment and on two app builds it exited 0 in about 70 ms (190 to 196 packages). `uv` needs a
  writable cache directory to run. Whether the original single-pass build behaves the
  same was not tested.
- **A local `git clone` of a directory fails on overlay storage** (hardlinks); a test repository
  needs a `file://` URL.
- **`FROM <name>@sha256:<digest>` is not enough on Docker (corrected 2026-12-27; wording is Claude's).**
  The earlier note said a locally built image can be named that way on both engines. A repeat test on
  Docker 29.10.2 (containerd store) found it fails ("pull access denied", Docker looked in a remote
  registry) for a freshly built local image, and works only after some build has used that image by
  tag. `<name>:<tag>@sha256:<digest>` works first time on Docker **and** Podman 5.4.2, and both
  refuse a wrong digest. `cairn` uses that form (`parent_image_reference`). Podman needs the
  `localhost/` prefix; its digest is `.Digest`, Docker's is `.Id`.
- **`FROM ${PARENT_IMAGE}` with the default `parent` (a stage name) resolves on Podman and on Docker**
  (a two-stage test file). With `PARENT_IMAGE` given, the unused `parent` stage is not built on
  either engine.

## Not measured

The cached recipe and the parent on Docker; a cold cache mount; a registry push without the unpack;
`--resolve-deps`; why a downstream fork reports about 3 minutes for a full build.

## The parent image and `BR-BUILD-015` (2026-12-27; wording is Claude's, not yet read by Brian)

- The stage tag `cairn-cache/<image_name>:builder` stays as `BR-BUILD-015` states, podman only. With a
  parent it covers the child's `builder` stage, which then holds only the custom apps.
- The parent is not a stage to name. It is built as an image of its own and tagged
  `cairn-parent/<image_name>:<input hash>`, so it is never `<none>` and a prune of untagged images
  does not collect it. The stage tag **moves** with each build; a parent's tag is **one per input
  hash** and parents coexist. What bounds them is the retention rule of `BR-BUILD-021` (newest N,
  default 2), not `BR-BUILD-015`.
- The parent is a named build result, not an intermediate stage, so it is built and tagged on
  Docker as well as podman. Not yet built on Docker.
- Measured: an app rebuild on a parent took 4 s, 14 s and 265 s for three apps, against 1,403 s for a
  full cold build.

## The final image as a continuation of the parent (2026-12-28 and 29; wording is Claude's, not yet read by Brian)

Measured to decide `ADR-088`. One 8-core NVMe build host, Frappe v16.68.0 and ERPNext v16.64.1 in the parent, HRMS
in the child, Chromium off, Podman 5.7.0 and Docker 29.10.2 on the same host. M is the recipe as it was (a `builder`
stage, then a clean `backend` stage that copies the bench); L1 builds the final image directly on the parent and
installs and removes the toolchain inside one `RUN`. Protocol written before the runs; raw data kept privately.

| Child rebuild, caches warm (median of 3) | M | L1 |
| --- | ---: | ---: |
| Podman | 296 s (range 4 s) | 136 s (range 30 s) |
| Docker | 433 s (range 24 s) | 182 s (range 7 s) |

- Cold (parent plus child, two runs each): Podman M 718 s and 661 s, L1 528 s and 517 s; Docker M 865 s and 860 s, L1 681 s
  and 676 s.
- Where the time went in M: the copy into `backend` took about 160 s on Podman. On Docker the copy was cheaper
  (86 s) but layer export (150 s) and unpack (97 s) took 246 s, against 58 s for L1: both scale with the bytes
  of new layers (about 5 GB against about 1 GB).
- Keeping the toolchain in the image (a variant) saved about 16 s over removing it and added about 500 MB. Apt
  cache mounts in the child made no measurable difference.
- Final image: 5.88 GB (M) against 5.93 GB (L1) on Podman.
- **Fidelity:** L1's installed package set equals M's (202 packages) on both engines; files, apps, assets and
  imports match. An app with two source-only native dependencies (`pycairo`, `python-ldap`) compiled and imported
  the same in both.
- **A defect:** a lineage image leaves `/home/frappe` owned by `root` (a change deep under it, with the cache
  mount, makes Podman write it that way; the old `builder` stage did too, hidden by the copy into a clean base).
  `fontconfig` then cannot cache and prints "No writable cache directories". Found only because importing
  `weasyprint` printed it: a package list and file count did not show it. A `chown` inside an existing `RUN`
  fixes it (`BR-BUILD-026`).
- **Unpinned dependencies drift:** two parents built hours apart differed in Python package versions (`fastapi`
  0.170.0 against 0.170.1, `numpy` 2.5.5 against 2.6.0) and in asset bundle hashes. Not a lineage effect.
- Test-harness traps worth knowing: a cache mount shared between variants lets one build reuse wheels another
  compiled (a "compile" test then compiles nothing); `git` honors `safe.directory` only from global config, not
  the environment; `bench get-app` treats a local path as an existing working tree, so a bare repository fails.
- Not measured: a registry push and compressed sizes; Docker without the `chown` fix; a native extension whose
  runtime library is absent from the base system; other manifests and hosts.

## Checking the lineage recipe with `cairn-build` itself (2026-12-29)

The recipe from `ADR-088` was checked with the real `cairn-build`, built from `git archive HEAD` so it held exactly
what a fresh checkout holds, on Podman 5.7.0 and Docker 29.10.2 on one build host. Frappe v16.68.0, ERPNext v16.64.1
and `hrms` (`version-16-hotfix`), Chromium off, no caches.

- **First build (parent plus child):** 8m 33s on Podman, 11m 30s on Docker. A second `--rebuild` found "Parent image
  ... already built" and finished in 4 s and 2 s (everything cached; it shows the parent is reused, not the cost of a
  changed app, which the prototype measured).
- **Fidelity, both engines:** the final image's installed package set equals the `base` stage's (202 packages); no
  compiler in the image; `/home/frappe` owned by `frappe`; `weasyprint` imports with no fontconfig error; the parent's
  tag and digest are in the image labels.
- **`cairn-build prune`:** with an image tagged only `cairn-cache/lineage-check:builder` planted, a dry run listed it as
  "old build cache" with the notice, `--yes` removed it, and the lineage image and the parent were untouched, on both
  engines. (An earlier attempt planted the tag on the final image, which also carries other tags; prune correctly left
  it alone.)
- **A trap the unit tests could not see:** `.gitignore` ignores every directory named `build/`. The new scripts first
  lived in `resources/build/`, so they were never committed or packaged; every test passed in the working tree, and the
  installed package refused to start ("copies build inputs that are absent from the recipe tree"). Only running the
  installed package showed it. The scripts moved to `resources/`, and a test now fails if git ignores any path the
  `Containerfile` copies.
- **The scripts are copied into the image (a few KB), not bind-mounted:** a bind mount's content is not part of every
  engine's layer-cache key, a `COPY` layer's is, so a script edit must invalidate the cache.

