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
- **A locally built image can be named `FROM <name>@sha256:<digest>`** on Podman and on Docker, with
  no push. Docker's digest equals the image id; Podman's differs from its id. Whether the reference
  still resolves after the tag moves was not tested.

## `required_apps` check (verified 2026-12-27; wording is Claude's, not yet read by Brian)

Run in a throwaway container of the HRMS test image (Frappe, ERPNext and HRMS, `version-16`), no
network, nothing kept:
- `hrms/hooks.py` has `required_apps = ["frappe/erpnext"]`; Frappe and ERPNext declare none. Importing
  `<app>.hooks` with the bench's Python returns it with no site and no database.
- Entries can be `erpnext`, `frappe/erpnext`, a git URL, or any of those with `@branch`. Frappe's own
  `parse_required_app_name` (`frappe/installer.py`) resolves the name locally; a snippet with the same
  logic gave the right names.
- A snippet that imports every app in `sites/apps.txt`, reads `required_apps`, and exits 1 for any
  named app not in `apps.txt`: exit 0 with all three apps; exit 1 with "hrms requires
  'frappe/erpnext', which is not in the manifest" when ERPNext was removed from `apps.txt`; exit 0
  when only HRMS was removed.
- Frappe's `install_app` installs each required app first, whatever the order in `apps.txt`, and
  raises "App <name> not in apps.txt" when one is absent (read from source, not run). So the
  manifest order of an app and its requirement does not matter to install; the absence does.
- Not tested: Frappe `version-15` or earlier, an app whose `hooks.py` fails to import, a build with
  the check in the real recipe.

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
