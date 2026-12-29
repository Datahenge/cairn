---
status: authoritative
owner: technical
purpose: ADR-088 — the final image is built directly on the parent image (one lineage, no copy stage), and the build toolchain is installed and removed inside the same build step that uses it
---

# ADR-088 — The final image is built on the parent, and the toolchain is removed in the step that uses it

**Decided:** 2026-12-29, by Brian ("Yes, adopt the lineage (L1) design"), after reading the measurements
below. **The wording of this document and of `BR-BUILD-024` to `-026` was written by Claude after that
decision and has not been read by Brian.** Where this document makes a proposal that Brian has not
confirmed, it says so ("Claude's proposal").

**Adds:** `BR-BUILD-024`, `BR-BUILD-025`, `BR-BUILD-026`. **Amends:** `ADR-087` (its parent image stands;
what changes is how the final image is formed) and `BR-BUILD-021`. **Relates to:** `BR-BUILD-015`
(see "Not decided"), `BR-BUILD-020`, `-022`, `-023`, `ADR-027`, `ADR-059`.

## Context

With a parent image (`ADR-087`) the recipe still built the final image in a second way: the child
`builder` stage ran `FROM` the parent, and a clean `backend` stage (`FROM base`) copied the finished bench
out of it with `COPY --from=builder`. That copy exists so the compilers and development libraries, which the
parent installs and never removes, stay out of the final image. It writes the whole bench (about 4.9 GB, over
300,000 files) a second time as one new layer on every build.

Prototype, 2026-12-28 and 2026-12-29 (scratch files, not in `src/`; protocol written before the runs;
Frappe v16.68.0 and ERPNext v16.64.1 in the parent, HRMS in the child; one 8-core build host with NVMe; Podman
5.7.0 and Docker 29.10.2 on the same host). Four variants were built: **M** (the recipe as it was), **L0**
(the child as the final image, toolchain kept), **L1** (the child as the final image, toolchain installed and
removed inside the same `RUN`), **L2** (L1 plus apt cache mounts).

| Rebuild of the child, parent present, caches warm (median of three) | M | L1 |
| --- | ---: | ---: |
| Podman | 296 s | 136 s |
| Docker | 433 s | 182 s |

| Cold (parent plus child) | M | L1 |
| --- | ---: | ---: |
| Podman, two runs | 718 s, 661 s | 528 s, 517 s |
| Docker, two runs | 865 s, 860 s | 681 s, 676 s |

- On Podman L0 took 120 s and L2 134 s (L1 and L2 were not distinguishable). L0 ships `gcc` and adds about
  500 MB to the image.
- The new layers above the parent are about 1 GB in L1 against about 5 GB in M. On Docker the saving is mostly
  the layer export (150 s against 30 s) and the unpack into the image store (97 s against 28 s), which scale with
  the bytes written.
- The final image is 0.7% larger in L1 than in M (5.93 GB against 5.88 GB on Podman).
- Fidelity: L1's installed package set equals M's (202 packages), as do the bench's files, apps, assets and
  imports. A test app with two source-only native dependencies (`pycairo`, `python-ldap`) compiled and imported
  in L1 exactly as in M on both engines.
- **A defect was found and its fix verified:** a lineage image leaves `/home/frappe` owned by `root` (in the tested combination,
  a change deep under `/home/frappe` together with the cache mount makes Podman write that directory as `root`;
  the old `builder` stage had the same quirk, hidden because the final image started again from `base`), which stops
  `fontconfig` caching (visible as "No writable cache directories" when `weasyprint` is imported). One `chown`
  inside an existing `RUN` fixes it.

Details, limits and the raw data are in `docs/technical/04i-lessons-image-build-time.md`.

## Decision

Brian chose the L1 design (not L0, not L2) on 2026-12-29.

1. **The final image is the child build itself.** It starts `FROM` the parent image (`BR-BUILD-021`), installs
   the apps the parent does not hold, and adds the image's runtime settings (entrypoint, volumes, scripts). There
   is no stage that copies the bench into a fresh base (`BR-BUILD-024`).
2. **The toolchain is removed in the step that uses it.** The compilers and development libraries are
   installed and removed inside one build step, in the parent's build step and again in the child's, and the
   step removes exactly the packages it added. The final image's installed package set equals the base
   stage's (`BR-BUILD-025`).
3. **`/home/frappe` is owned by the build user in the final image** (`BR-BUILD-026`).

## Consequences

- A rebuild after an app change takes less than half as long on both engines, and a cold build a fifth to a
  quarter less (21% on Docker, 24% on Podman), on the measured host and manifest. A push carries about 1 GB of new layers instead of about 5 GB (layer
  sizes; compressed size and a real push were not measured).
- The child pays the toolchain's install and removal on every build (about 16 to 19 s on the measured host),
  because it cannot know in advance whether an app compiles native code.
- The build's `RUN` bodies move out of the `Containerfile` into script files under `src/cairn/recipe/resources/`,
  so one shell script can install, run the real step as the build user, and remove what it added.
- Small residues remain in the final image against today's: a `~/.yarn` stub, two `dpkg` state files
  (`statoverride`, `statoverride-old`) and three directories under `/usr/share/doc` left by the purge (contents not
  checked).
- The parent's layers are part of every final image, so they travel with a push. `ADR-087` decision 4 (the
  parent is a local tag, not pushed as its own image) still holds.
- Two parents built at different times can differ in Python package versions and asset bundle hashes, because
  dependencies are not pinned. That was seen during the prototype and is **not caused by this decision**; it is
  recorded so nobody mistakes it for a defect of the lineage.

## Not decided (Claude's proposals; Brian has not confirmed any of them)

- **Retire `BR-BUILD-015`** and the cache-stage naming pass. The pass names the recipe's `builder` stage so a
  prune cannot discard it; under this design no such stage exists, and the final image is tagged and carries
  every layer. *Proposal:* mark `BR-BUILD-015` superseded and remove the pass from `build.py` and `cli_build.py`.
  Open with it: what to do about `cairn-cache/*` tags that earlier builds left on a build host (leave them, or
  have `prune` remove them).
- **Where the toolchain's package list lives.** *Proposal:* one file, `resources/toolchain.txt`, read by the
  script, instead of two copies.
- **How the purge is checked.** *Proposal:* a unit test over the real recipe files (the install and removal are in
  the same script and the scripts are in the build-input list `BR-VEND-003`), plus a manual engine check recorded
  in the lessons file; there is no automated image test today.

## Not tested

- A native extension whose runtime library is **not** already in the base system: the purge would remove it in
  L1, and M's final image would also lack it (the same exposure), but no such app was built.
- A registry push, and the compressed layer sizes.
- Docker without the `chown` fix (the Docker runs included the fix).
- One host, one manifest, three warm runs and two cold runs per engine.

## Rejected alternatives

- **L0, keep the toolchain in the final image.** About 16 s faster than L1 on Podman, 500 MB larger, and it
  ships compilers in a production image. Not chosen by Brian.
- **L2, apt cache mounts in the child.** No measurable benefit over L1 on Podman. Not chosen.
- **Leave the `COPY --from=builder` stage as it is.** The cost it avoids (compilers in the image) is avoided
  here by removing them in the step that uses them.
