---
status: authoritative
owner: requirements
purpose: BR-BUILD requirements — building a custom ERPNext image from a manifest.
---

# BR-BUILD — Image Build Requirements

_Status: **approved** 2026-07-21 (living — may be revised via CHANGELOG) · Last updated: 2026-12-26_

Requirements for building a custom ERPNext image from a manifest, using cairn's own owned
`custom/Containerfile` recipe. Conventions: see `/CLAUDE.md`. Decisions cited:
`ADR-004`, `ADR-009`, `ADR-011`, `ADR-015`, `ADR-052`, `ADR-059`, `ADR-061`, `ADR-087`.

---

## Manifest & inputs

**`BR-BUILD-001`** — cairn MUST build a custom image from a standalone `cairn.toml`
declaring exactly one, environment-agnostic image. *(ADR-015)*

**`BR-BUILD-002`** — The manifest MUST provide `[cairn] image_name`; a `[cairn.frappe]`
section (`url`, `ref`) driving `FRAPPE_PATH`/`FRAPPE_BRANCH`; an **ordered** `[[cairn.apps]]`
list (`name`, `url`, `ref`) for ERPNext + custom apps; and `[cairn.build]` knobs
(`python_version`, `node_version`, `install_chromium`) with an optional passthrough for the
long tail (`debian_base`, `wkhtmltopdf_*`). It MAY provide an optional `[cairn] environment`
string — the manifest's single declared environment (`BR-DEPLOY-009`, `ADR-052`), which no
build reads or writes by default (see `BR-CLI-002a` for the opt-in `--assign-tag` flag) — and
an optional `[cairn] series` naming the legible half of the image tag (`BR-BUILD-008`,
`ADR-032`). A manifest declares **at most one** environment; there is no table, no list, and
no cross-manifest reference — `ADR-052`. *(ADR-015, ADR-032, ADR-052)*

**`BR-BUILD-003`** — `[[cairn.apps]]` is **order-significant**: cairn MUST preserve manifest
order into `apps.json` and into the deploy-time install sequence, and MUST NOT reorder or
resolve dependencies. This rule MUST be documented in `README.md`, and every shipped
`cairn.toml` template/example MUST carry an inline comment declaring the list ordered.
*(ADR-015)*

**`BR-BUILD-004`** — Frappe MUST be supplied via the `FRAPPE_*` build-args, never in
`apps.json`; `apps.json` MUST contain only ERPNext + custom apps. *(frappe_docker interface)*

## Ref resolution (Option A — resolve-and-record)

**`BR-BUILD-005`** — Refs pin by **branch or tag only** (raw commit SHA unsupported). cairn
MUST resolve every ref (Frappe + each app) to its commit at build time and record it in
provenance; it MUST NOT freeze commits into the build. The manifest SHOULD pin to tags;
cairn SHOULD warn when a moving branch is used — deliberately, not merely tolerated: it lets
a manifest auto-track a target's latest release, at the cost of reproducibility (`ADR-015`
has the tradeoff). *(ADR-015)*

**`BR-BUILD-006`** — `apps.json` MUST be passed only as a **build secret**
(`--secret id=apps_json`), never as a build-arg. *(ADR-015, ADR-027)*

## Build invocation

**`BR-BUILD-009`** — cairn MUST build using its own owned `images/Containerfile` with
`src/cairn/recipe/` as the build context, and MUST enforce the `VEND` precondition first:
`BR-VEND-003` (build-input completeness). *(ADR-004)*

**`BR-BUILD-010`** — cairn MUST pass the `[cairn.build]` knobs as the matching build-args and
MUST record the effective values (including Containerfile defaults where unset) in
provenance. *(ADR-015)*

**`BR-BUILD-015`** *(name the build-cache stage)* — On **podman**, after a build that
actually ran, cairn SHOULD tag the recipe's Containerfile's `builder` stage
`cairn-cache/<image_name>:builder` (podman stores this as `localhost/…`). `--no-cache-tag`
disables it.

An untagged `builder` stage (measured 4.63 GB, against 2.75 GB for the final image) invites a
`prune`, which turns every later build cold with no error. A tag is a pointer: it changes no
digest and costs no disk (0.762 s, every step a cache hit).

Constraints, each load-bearing:
- **podman only.** Docker keeps build cache in a separate store rather than as images, so
  there is no stage to name and `--target` would make BuildKit **materialize** several GB
  that otherwise never exist. See the `ADR-027` amendment.
- **Only after a build that ran** — never after a `BR-BUILD-014` short-circuit, and never as
  a standalone verb. The pass is cheap *only* against a warm cache; if the stage was pruned,
  the identical command is a full `bench init`.
- **The tagging pass MUST NOT pass `--no-cache`**, even when the build did. It exists to
  name what that build just produced.
- **Best-effort.** A failure is reported, never raised: the image is already built.
- The tag **moves** with each build, like `latest`. Superseded stages revert to untagged and
  become collectable; tagging per input hash would pin every one of them forever. *(lessons §12, ADR-027,
  ADR-032, BR-CLI-018)*
- **With a parent image (`BR-BUILD-021`):** this stage tag is unchanged. The parent carries its own tag
  (`cairn-parent/<image_name>:<input hash>`, never untagged, bounded by retention), on Docker too.

**`BR-BUILD-020`** *(keep download caches out of the committed layer; confirmed by Brian
2026-12-26)* — The recipe's `bench init` step MUST NOT leave the package managers' download caches
(yarn and uv, under the build user's `~/.cache`) in the layer it commits: the final image never uses
them (its `backend` stage copies only `/home/frappe/frappe-bench`). The mechanism is a build cache
mount, `--mount=type=cache,id=cairn-yarn-uv,target=/home/frappe/.cache,uid=1000,gid=1000`, on that
step; the `id` keeps cairn's cache apart from other tools' caches that share the target path. The
change MUST NOT alter what ends up in the bench directory, and MUST NOT change the cache-busting
input (`BR-BUILD-007`).

Measured: the layer fell from 8.66 GB to 3.91 GB (`docs/technical/04i-lessons-image-build-time.md`).
Constraints:
- The mount's contents are build-host state outside any image and safe to delete (the next build is
  cold). cairn does not relocate or clean them. A fresh CI runner starts empty.
- Works on Podman; a small test passed on Docker (the full recipe was not built there).

**`BR-BUILD-021`** *(parent image; `ADR-087`, 2026-12-26, apps rule 2026-12-27; not yet implemented)* — cairn MUST build a **parent
image** holding the base system, Frappe and the manifest's leading run of apps pinned to a tag, and
MUST build the final image `FROM` it, so a build whose only change is to later apps does not rerun
Frappe's or the earlier apps' clone, install or asset build. The parent's apps install before every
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
- Provenance (`BR-BUILD-011`) MUST record which parent the image was built from.

**`BR-BUILD-022`** *(a dependency conflict fails the build; requested by Brian 2026-12-26)* —
After the apps are installed, the build MUST run `uv pip check` against the bench environment and
MUST fail when it reports a conflict, with uv's message in the output. A conflict is otherwise
silent: a test app pinning `Werkzeug==2.3.8` built with exit 0 (`docs/technical/04i-lessons-image-build-time.md`).

**`BR-BUILD-023`** *(a missing required app fails the build; Brian 2026-12-27)* — After
the apps install, the build MUST read each installed app's `required_apps` hook and MUST fail,
naming both apps, when a required app is not among the installed apps. cairn MUST NOT resolve or add
apps itself: the manifest is the contract, so apps stay explicit and the image hash covers them.
Order does not matter (Frappe's installer installs requirements first). It runs with `BR-BUILD-022`,
after the child's apps. Verified: `04i-lessons-image-build-time.md`.

## Provenance

**`BR-BUILD-011`** — On a successful build, cairn MUST stamp provenance onto the image as OCI
labels (via the build engine's `--label`, `ADR-027`), recording: `image_name`; the **client**
owning the manifest, where one is derivable (`ADR-079`); resolved Frappe + app commits
with their source refs; effective build args; both tags; the owned recipe's own provenance
(cairn's package version and the git commit covering `src/cairn/recipe/` at
build time — there is no separate upstream pin to record, `ADR-059`); the input-hash; and a
timestamp. cairn MAY emit a sidecar marker into the deployment working directory, and MUST NOT
write markers into its own installation or source tree. The concrete label schema is
`ADR-030`. *(ADR-011, ADR-030, ADR-059, ADR-079)*

The **client** is the client segment of the manifest's canonical home (`BR-CLI-022`,
`provision.client_from_manifest`). cairn MUST also stamp a **manifest id**: a short, deterministic
digest of `(client, image_name, environment)`, built so that no combination of values can be
re-partitioned into a different triple with the same digest, and so that a manifest declaring no
environment cannot collide with one that does. A manifest outside the canonical home has no
derivable client, and cairn MUST omit **both** labels rather than guess at either.

The manifest's declared `environment` MUST NOT be stamped in plain text: the image stays
environment-agnostic (`BR-BUILD-001`, `BR-DEPLOY-009a`) so that promotion moves a tag rather than
rebuilding. A label is immutable, so one naming an environment would state an intent that is
wrong the moment the image is promoted; the opaque id states no intent and records only which
manifest produced the image, which does not expire. The id MUST NOT enter the input hash — like
`series` (`ADR-032`) it is a label, not an input, and were it an input, renaming an environment
would invalidate every existing image. *(ADR-079)*

**`BR-BUILD-012`** — cairn MUST offer a `--dry-run` that emits the resolved `apps.json`, the
exact build command, the computed tags, and the intended provenance, without
building. *(BR-CLI)*

## Reproducibility bar

**`BR-BUILD-013`** — cairn's guarantee is **input-deterministic** (same resolved inputs →
same declared image), not bit-for-bit hermetic; this limit MUST be documented. *(ADR-004,
ADR-059)*

## Private `github.com` apps

**`BR-BUILD-016`** *(one token, `github.com` only)* — cairn MAY authenticate a manifest app's
`github.com` URL with an operator-provided token, read from `$CAIRN_GITHUB_TOKEN`. Not a
`BUILD_CONFIG_KEYS` entry — no `builder.toml` counterpart, by design: that file is shared and
group-writable (`BR-DEPLOY-022`), the wrong place for a secret; rule 4's "cairn stores no
secrets" applies here as to every other credential (`BR-DEPLOY-011`, `ADR-017`).

Where a token is configured, cairn MUST use it for all three places it talks to a `github.com`
remote: ref resolution (`git ls-remote`, `BR-BUILD-005`), the `apps.json` build secret
(`BR-BUILD-006`), and the builder stage's frappe clone (`ADR-077`). Five things are
load-bearing:

1. **Scoped to `github.com` exactly.** Injected only when a URL's host is exactly `github.com`
   over `http`/`https` — never any other host, never an SSH form (`git@github.com:...`,
   `ssh://…`), which needs a live handshake, not Basic-auth. Sending the token to an
   unrelated host would leak it there.
2. **The manifest never carries it.** `cairn.toml` app URLs stay plain and portable
   (`BR-BUILD-001`); the token is layered on only at the git invocation itself — in memory
   for `ls-remote`, inside the ephemeral, owner-only `apps.json` secret file for the build —
   never written back into anything persistent.
3. **Provenance stays plain.** Resolved-ref URLs on the image (`BR-BUILD-011`), `--dry-run`
   output (`BR-BUILD-012`), and every error message MUST show the untouched URL. Where a
   tool's own output might quote a credentialed URL back (e.g. git's error text on a failed
   `ls-remote`), cairn MUST redact the token first.
4. **One token per build, not one token per host.** One `$CAIRN_GITHUB_TOKEN` covers every
   private app in a single build; per-app/per-org credentials stay a non-goal. A build host
   MAY serve several clients (`BR-CLI-022`) whose tokens MUST NOT be assumed interchangeable;
   `github_auth.py` is unchanged — *which* value it sees per client is external
   (`BR-CLI-023`'s `EnvironmentFile=`, or the operator's shell), never multiplexed in code
   (`ADR-065`).
5. **A missing token is named as a candidate.** When `ls-remote` fails against a `github.com`
   URL with no token configured, cairn's error MUST point at `$CAIRN_GITHUB_TOKEN` as a
   possible fix, alongside git's own failure line — git's own wording (e.g. "could not read
   Username") names the symptom, not the missing token.

Frappe is **not** exempt. Its URL and ref stay plain in the `FRAPPE_*` build-args
(`BR-BUILD-004`); its *credential* does not travel that way. Where a token is configured,
cairn MUST supply it to the builder stage's frappe clone as a **build secret**, on the same
terms as `apps.json` (`BR-BUILD-006`). Anonymous `github.com` access is not a guaranteed
floor, so a public frappe fails exactly as a private one would. *(ADR-077)*

**`BR-BUILD-019`** *(anonymous refusal is named)* — a token stays optional: with none
configured cairn MUST still build, warning once that the clone runs unauthenticated. When a
build fails because `github.com` refused an unauthenticated operation, cairn MUST name
`$CAIRN_GITHUB_TOKEN`; git's own wording (`could not read Username`) names a terminal prompt
that was never the problem. *(ADR-077)*
*(BR-BUILD-001, BR-BUILD-004, BR-BUILD-005, BR-BUILD-006, BR-BUILD-011, BR-DEPLOY-011,
BR-DEPLOY-022, ADR-017, ADR-067, ADR-077)*

---

## Cross-references
- Cache-busting, the tag scheme, input-hash reuse, and the ownership marker:
  [`02a-build-tagging.md`](02a-build-tagging.md) (`BR-BUILD-007`, `008`, `014`, `014a`, `018`).
- Precondition `BR-VEND-003` is enforced here.
- The `cairn-build build` command surface is specified under `BR-CLI`.
