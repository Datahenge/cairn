"""Reclaim disk on the build machine, without touching the build cache (BR-CLI-018).

Repeat builds of one manifest used to leave a trail of nameless multi-gigabyte images —
the condition `BR-BUILD-014` now prevents at the source. This command clears what is
already there, and what a deliberate `--rebuild` produces later.

**Candidates, then a grace window — nothing in between protects an image anymore.**

1. *Only images cairn built, and not currently claimed by a target role.* Candidates come
   from :func:`cairn.images.inspect_local`, which admits an image only if it carries cairn's
   own provenance labels and does **not** carry the `cairn-adopt-owned` marker
   (`BR-DEPLOY-023`, `ADR-072`) — a target role on this host is running it, and reclaiming it
   is `cairn-adopt prune`'s job, not this one's. Since `--label` values are applied at the
   **final** commit, a multi-stage *stage* image never has them either — so the owned
   Containerfile's `builder` stage, the thing that lets a rebuild skip `bench init`, is
   outside this command's reach by construction rather than by care (lessons §12). This is
   why selection is never written against "dangling": on podman an untagged image may be
   cache, and deleting it silently converts every later build into a cold one.
2. *Nothing else is protected.* `ADR-061` originally protected every image carrying any tag
   other than the `cairn-build-owned` marker unconditionally, because prune had no signal for
   "still in use" beyond its own marker. `ADR-072` gives it one — restriction 1's exclusion —
   so a **pushed** image nothing local needs anymore is now eligible too, alongside an image
   still carrying only the owned marker (built here, shared nowhere) and a fully untagged
   orphaned rebuild (tags, marker included, already moved to a newer image under the same
   input hash). Removing an eligible image never needs the engine's ``--force`` — cairn never
   passes it — but a still-owned image usually carries several live tags at once (primary,
   moving, marker), and engines refuse to remove a multiply-tagged image by id without
   forcing it; so removal drops each tag reference in turn, the last one being what actually
   frees the disk (`ADR-061`).
3. *Only beyond the newest `keep` of each input hash.* A grace window for a build that might
   still be pushed any moment, not rollback headroom — build-machine storage carries no such
   guarantee; a registry is what that promise belongs to. `keep` counts a group's newest
   members regardless of ownership status, so a stale-but-recent orphan still gets the same
   grace a stale-but-recent owned image does. Applied per input hash because images under
   different hashes are different images and not each other's history.

Volumes and containers are never touched under any option (`ADR-022`).
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass

from .config import Retention
from .errors import ImageQueryError
from .images import ImageGroup, LocalImage, format_size, group, parent_name

#: Ceiling on one removal; deleting a layer tree is disk-bound but not unbounded.
REMOVE_TIMEOUT_SECONDS = 300


@dataclass(frozen=True)
class PrunePlan:
    """What a prune would remove, and what it deliberately would not."""

    removals: tuple[LocalImage, ...]
    kept: tuple[LocalImage, ...]
    #: Images restriction 4 skipped because they carry no manifest id (`BR-CLI-018`,
    #: `ADR-079`). Reported, never removed on that axis, left for an administrator.
    legacy: tuple[LocalImage, ...] = ()
    #: Images restriction 4 skipped because they exist nowhere but this machine, while
    #: `require_pushed` holds (`BR-CFG-016`).
    unpushed: tuple[LocalImage, ...] = ()
    #: Parent images kept (`BR-BUILD-021`); the ones removed are in ``removals``.
    parents_kept: tuple[LocalImage, ...] = ()
    #: Leftover ``cairn-cache/*`` build-cache images (`BR-CLI-018`); also in ``removals``.
    legacy_cache: tuple[LocalImage, ...] = ()

    @property
    def reclaimable(self) -> int:
        return sum(image.size for image in self.removals)

    @property
    def is_empty(self) -> bool:
        return not self.removals


def select(groups: list[ImageGroup], keep: int) -> PrunePlan:
    """Decide what to remove: every candidate beyond the newest *keep* of its group.

    *groups* is assumed already filtered to cairn's own, not-currently-adopted candidates
    (`images.inspect_local`) — nothing here protects an image further; `keep` is only ever a
    grace window (`BR-BUILD-018`, `ADR-061`, `ADR-072`).
    """
    if keep < 1:
        raise ValueError("keep must be at least 1")

    removals: list[LocalImage] = []
    kept: list[LocalImage] = []

    for image_group in groups:
        for position, image in enumerate(image_group.images):
            if position < keep:
                kept.append(image)
            else:
                removals.append(image)

    return PrunePlan(removals=tuple(removals), kept=tuple(kept))


def select_parents(parents: list[LocalImage], keep: int) -> PrunePlan:
    """Keep the newest *keep* parent images of each image name; the rest go (`BR-BUILD-021`).

    *parents* is :func:`cairn.images.inspect_parents`'s answer, newest first. A count, never an
    age (`BR-CFG-016`'s reason). Removing a parent costs one full build the next time its inputs
    recur, and nothing else: an image built from it keeps the layers it shares.
    """
    if keep < 1:
        raise ValueError("keep must be at least 1")

    seen: dict[str, int] = {}
    removals: list[LocalImage] = []
    kept: list[LocalImage] = []
    for image in parents:
        name = next((n for tag in image.tags if (n := parent_name(tag))), "")
        seen[name] = seen.get(name, 0) + 1
        (kept if seen[name] <= keep else removals).append(image)
    return PrunePlan(removals=tuple(removals), kept=tuple(kept))


def select_by_manifest(
    groups: list[ImageGroup], keep_last: int, *, require_pushed: bool
) -> PrunePlan:
    """`BR-CLI-018`'s fourth restriction: keep the newest *keep_last* groups per manifest.

    Restriction 3 (:func:`select`) bounds duplicates *within* one set of build inputs and
    cannot bound disk — collapsing each input hash to its newest still retains one image per
    hash forever, so N distinct hashes retain N images. This bounds how many builds a manifest
    keeps, which is the axis that actually bounds disk (`ADR-079`).

    Grouping is by the opaque manifest id, never by a readable environment name: two manifests
    of one client that differ only by environment are distinguishable here without the image
    ever stating which environment it is for (`BR-BUILD-001`, `BR-DEPLOY-009a`).

    Two populations are exempt from **this restriction only** — restrictions 1 to 3 still
    applied to them upstream:

    * **Legacy** — no manifest id. cairn cannot tell which manifest built the image and cannot
      find out, since labels are immutable and a relabel means a rebuild. Never removed here,
      always reported, left to the administrator.
    * **Unpushed**, while *require_pushed* holds — an image still carrying `cairn-build-owned`
      exists nowhere else, so removing it destroys the only copy. `ADR-072` is not overturned:
      `require_pushed = false` restores exactly its behaviour.
    """
    if keep_last < 1:
        raise ValueError("keep_last must be at least 1")

    buckets: dict[str, list[ImageGroup]] = {}
    legacy: list[LocalImage] = []
    for image_group in groups:
        identity = image_group.newest.manifest_id
        if not identity:
            legacy.extend(image_group.images)
            continue
        buckets.setdefault(identity, []).append(image_group)

    removals: list[LocalImage] = []
    kept: list[LocalImage] = []
    unpushed: list[LocalImage] = []
    for members in buckets.values():
        for position, image_group in enumerate(members):
            for image in image_group.images:
                if position < keep_last:
                    kept.append(image)
                elif require_pushed and image.is_owned:
                    unpushed.append(image)
                else:
                    removals.append(image)

    return PrunePlan(
        removals=tuple(removals),
        kept=tuple(kept),
        legacy=tuple(legacy),
        unpushed=tuple(unpushed),
    )


def plan_for(groups: list[ImageGroup], keep: int, retention: Retention) -> PrunePlan:
    """Apply restriction 3, then restriction 4 to whatever survived it (`BR-CLI-018`).

    The two are concentric, not alternatives: an image must survive **both**. Restriction 3
    collapses each input hash to its newest `keep`; restriction 4 then bounds how many of
    those a manifest retains. Running 4 over 3's survivors rather than over the original
    groups is what makes "both apply" true — an image 3 already condemned cannot be rescued by
    4's exemptions.

    With `[retention]` absent or disabled, restriction 4 does not run and the result is exactly
    what prune produced before `ADR-079`.
    """
    first = select(groups, keep)
    if not retention.enabled:
        return first

    second = select_by_manifest(
        group(list(first.kept)), retention.keep_last, require_pushed=retention.require_pushed
    )
    return PrunePlan(
        removals=first.removals + second.removals,
        kept=second.kept,
        legacy=second.legacy,
        unpushed=second.unpushed,
    )


def with_parents(plan: PrunePlan, parents: list[LocalImage], retention: Retention) -> PrunePlan:
    """Add the parent-image rule to *plan*; it runs whether or not retention is enabled.

    A parent is rebuildable and local only (`BR-BUILD-021`), so unlike the per-manifest sweep it is
    not opt-in: removing one costs a rebuild, and the count is what bounds its disk.
    """
    chosen = select_parents(parents, retention.keep_parents)
    return PrunePlan(
        removals=plan.removals + chosen.removals,
        kept=plan.kept,
        legacy=plan.legacy,
        unpushed=plan.unpushed,
        parents_kept=chosen.kept,
    )


def with_legacy_cache(plan: PrunePlan, leftovers: list[LocalImage]) -> PrunePlan:
    """Add every leftover build-cache image to the removals (`BR-CLI-018`, `ADR-088`).

    Earlier cairn versions tagged the recipe's `builder` stage ``cairn-cache/<image>:builder``
    (`BR-BUILD-015`, retired). Nothing refreshes those now and each held several GB, so every
    prune removes them, whether or not retention is enabled; the report names them separately.
    """
    return PrunePlan(
        removals=plan.removals + tuple(leftovers),
        kept=plan.kept,
        legacy=plan.legacy,
        unpushed=plan.unpushed,
        parents_kept=plan.parents_kept,
        legacy_cache=tuple(leftovers),
    )


def render(plan: PrunePlan, others: int) -> str:
    """Return the report shown before anything is removed (`BR-CLI-011`)."""
    if plan.is_empty:
        return "\n".join(
            [
                f"Nothing to remove: {len(plan.kept)} image(s) kept within the grace window.",
                *_parents_note(plan),
                *_exempt_note(plan),
                *_safety_note(others),
            ]
        )

    lines = [f"Will remove {len(plan.removals)} image(s):"]
    lines += [
        f"  {image.short_id}  {format_size(image.size):>9}  "
        f"{_kind(image, plan)}  "
        f"{', '.join(image.tags) if image.tags else 'no tags'}"
        for image in plan.removals
    ]
    lines.append(f"Reclaims {format_size(plan.reclaimable)}.")
    lines.append("")
    lines.append(f"Keeping {len(plan.kept)} image(s) within the grace window.")
    lines += _legacy_cache_note(plan)
    lines += _parents_note(plan)
    lines += _exempt_note(plan)
    lines += _safety_note(others)
    return "\n".join(lines)


def _kind(image: LocalImage, plan: PrunePlan) -> str:
    """Name what a removal is: its input hash, a parent image, or a leftover build-cache image."""
    if image in plan.legacy_cache:
        return "old build cache"
    return f"input hash {image.input_hash}" if image.input_hash else "parent image"


def _legacy_cache_note(plan: PrunePlan) -> list[str]:
    """Say why leftover build-cache images are listed (`BR-CLI-018`)."""
    if not plan.legacy_cache:
        return []
    return [
        f"Includes {len(plan.legacy_cache)} old build-cache image(s) that earlier versions of "
        f"cairn tagged cairn-cache/; builds no longer use them."
    ]


def _parents_note(plan: PrunePlan) -> list[str]:
    """Say how many parent images stay, so their number is never a surprise (`BR-BUILD-021`)."""
    if not plan.parents_kept:
        return []
    return [f"Keeping {len(plan.parents_kept)} parent image(s): the newest of each image name."]


def _exempt_note(plan: PrunePlan) -> list[str]:
    """Name what the per-manifest restriction skipped, and why (`BR-CLI-018`).

    Not optional and not decoration. A legacy image is deliberately left for an administrator
    to judge, and nobody can judge an image they were never shown — so the requirement to
    state what prune leaves alone is what makes "left to the administrator" a real handoff
    rather than a silent omission.
    """
    lines: list[str] = []
    if plan.legacy:
        lines.append(
            f"{len(plan.legacy)} image(s) predate the manifest label and are never removed by "
            f"manifest retention — cairn cannot tell which manifest built them, and a built "
            f"image cannot be relabelled. Remove them by hand if you want the space "
            f"({format_size(sum(image.size for image in plan.legacy))})."
        )
    if plan.unpushed:
        lines.append(
            f"{len(plan.unpushed)} image(s) exist nowhere but this machine and were kept; "
            f"removing one would destroy the only copy. Set retention's require_pushed to "
            f"false to include them."
        )
    return lines


def _safety_note(others: int) -> list[str]:
    """State plainly what is being left alone, so the omission is never a surprise."""
    if not others:
        return []
    return [
        f"{others} image(s) in local storage are never considered — this includes "
        f"build-cache stages and images a target role here is currently running, either of "
        f"which removing here would be wrong to touch."
    ]


def remove(engine_name: str, doomed: tuple[LocalImage, ...]) -> tuple[list[LocalImage], list[str]]:
    """Remove *doomed* one at a time, returning (removed, failure messages).

    One image per invocation so a single refusal — an image held by a stopped container,
    say — costs only that image rather than aborting the rest. The engine's ``--force`` is
    never passed: a removal that needs forcing is one cairn should report, not perform.

    A still-owned removal candidate usually carries several live tags at once (primary,
    moving, the ownership marker — `BR-BUILD-008`, `BR-BUILD-018`), and both engines refuse
    ``image rm <id>`` on a multiply-tagged image without ``--force``: removing "the image" by
    id when several names still point at it is treated as ambiguous. So each of an image's
    own tag references is removed in turn instead — the last one is what actually frees the
    disk — falling back to id-based removal only for an image with no tags at all
    (`ADR-061`).
    """
    removed: list[LocalImage] = []
    failures: list[str] = []

    for image in doomed:
        refs = image.tags or (image.image_id,)
        failure: str | None = None

        for ref in refs:
            command = [engine_name, "image", "rm", ref]
            try:
                result = subprocess.run(
                    command,
                    capture_output=True,
                    text=True,
                    timeout=REMOVE_TIMEOUT_SECONDS,
                    check=False,
                )
            except FileNotFoundError as exc:
                raise ImageQueryError(f"`{engine_name}` not found on PATH.") from exc
            except subprocess.TimeoutExpired:
                failure = f"{image.short_id}: timed out after {REMOVE_TIMEOUT_SECONDS}s"
                break

            if result.returncode != 0:
                detail = result.stderr.strip().splitlines()
                failure = f"{image.short_id}: {detail[0] if detail else 'removal failed'}"
                break

        if failure:
            failures.append(failure)
        else:
            removed.append(image)

    return removed, failures
