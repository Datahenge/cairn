---
status: authoritative
owner: requirements
purpose: BR-BUILD parent image, the final image built on it, the toolchain's removal and the build user's home ownership.
---

# BR-BUILD — Parent Image and Final-Image Requirements

Split out of [`02-build.md`](02-build.md) on 2026-12-29, which had reached its word-count ceiling.
This document owns how the build is **structured**: the parent image (`ADR-087`), the final image as a
continuation of it, and what the build removes. `02-build.md` keeps the rest of `BR-BUILD-*`, and
`BR-BUILD-022` and `-023` (the dependency and required-app checks) stay there.

Wording of `BR-BUILD-024` to `-026` is Claude's, written after Brian's 2026-12-29 decision in
[`ADR-088`](../adr/088-the-final-image-is-built-on-the-parent-and-the-toolchain-is-removed-in-the-step-that-uses-it.md);
Brian has not read it.

**`BR-BUILD-021`** *(parent image; `ADR-087`, 2026-12-26, apps rule 2026-12-27; not yet implemented)* — cairn MUST build a **parent
image** holding the base system, Frappe and the manifest's leading run of apps pinned to a tag, and
MUST build the final image `FROM` it, so a build whose only change is to later apps does not rerun
Frappe's or the earlier apps' clone, install or asset build. The final image is the child build itself, one lineage with the parent, with no copy stage (`BR-BUILD-024`, `ADR-088`). The parent's apps install before every
other app.
- **Which apps (Brian, 2026-12-27):** none is special by name, ERPNext included. A tag-pinned app is
  frozen by convention. Apps join the parent in manifest order while each is pinned to a tag; the
  **first branch-pinned app is the break point**, and it and every app after it install in the
  child, tag-pinned ones too (`BR-BUILD-003` forbids reordering). A raw commit is not a ref (`BR-BUILD-005`). cairn MUST print a notice when a branch-pinned app precedes a tag-pinned one.
- The parent's tag MUST be a hash of its own inputs only (the base build arguments and the commits
  of Frappe and the parent's apps, `BR-BUILD-007` and `-008`); a child app's commit MUST NOT change it.
- The child's `FROM` MUST name the parent by digest, not by tag.
- The parent MUST live on the build host only; a registry push waits for a later decision.
- The local tag is `cairn-parent/<image_name>:<input hash>`, one per hash, so a prune does not
  collect a parent and different pins coexist.
- **Retention (Brian: a rule is required, so parents cannot fill the disk):** `cairn-build prune`
  MUST keep only the newest N parents per image name and remove the rest, **whether or not**
  `[retention]` is enabled. N is the `[retention]` key `keep_parents` (`BR-CFG-016`), a count, never
  an age. The default is **2** (Brian, 2026-12-27, with the key and always-on).
- When an app's requirements conflict with the parent's dependency set, cairn MUST rebuild the
  parent, never patch it in place. `BR-BUILD-022` is how a conflict is found.

**`BR-BUILD-024`** *(the final image is the child build; `ADR-088`, decided by Brian 2026-12-29; wording Claude's, not yet read by Brian; not yet implemented)* —
The recipe MUST form the final image as a continuation of the parent image (`BR-BUILD-021`): it starts `FROM`
the parent, installs the apps the parent does not hold, and sets the image's runtime configuration (entrypoint,
volumes, start scripts). It MUST NOT form the final image by copying the bench into a fresh base stage. The
parent's layers are therefore part of the final image. *Measured: the copy was the largest step of an ordinary
rebuild (about 160 s on Podman, with a 150 s export and 97 s unpack on Docker); the lineage rebuilt in under half the time on both engines.*

**`BR-BUILD-025`** *(the toolchain is removed in the step that uses it; `ADR-088`, same status as `BR-BUILD-024`)* —
The compilers and development libraries a build needs (the recipe's `toolchain.txt`) MUST be installed and
removed **inside the same build step** that uses them, in the parent's step and in the child's step; a later
step cannot shrink an earlier layer. The step MUST remove exactly the packages it added, found by comparing the
installed package list before and after, and MUST run the real build as the build user, not as root. The final
image's installed package set MUST equal the base stage's, and it MUST NOT contain a compiler. The child
installs the toolchain on every build, because cairn cannot know whether an app compiles native code.

**`BR-BUILD-026`** *(the build user owns its home; `ADR-088`, same status)* — `/home/frappe` MUST be owned by the
build user in the final image. A lineage build otherwise leaves it owned by `root` (observed on Podman), which
stops `fontconfig` from caching and prints "No writable cache directories" when `weasyprint` is imported. The
fix MUST add no layer of its own beyond an existing step.
