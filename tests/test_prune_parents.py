"""Tests for keeping the newest parent images of each image name (BR-BUILD-021)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest

from cairn import images, prune


def _parent(name, hashed, minutes_old, *, prefix="localhost/"):
    return images.LocalImage(
        image_id="sha256:" + hashed.ljust(64, "0"),
        tags=(f"{prefix}cairn-parent/{name}:{hashed}",),
        created=datetime.now(UTC) - timedelta(minutes=minutes_old),
        size=4_000_000_000,
        labels={},
    )


@pytest.mark.parametrize(
    ("tag", "name"),
    [
        ("localhost/cairn-parent/erpnext-v16:0123456789ab", "erpnext-v16"),
        ("cairn-parent/erpnext-v16:0123456789ab", "erpnext-v16"),
        ("ghcr.io/acme/erpnext-v16:v16-abc", None),
        ("cairn-cache/erpnext-v16:builder", None),
        ("cairn-parent/:abc", None),
    ],
)
def test_parent_name_reads_only_a_parent_tag(tag, name):
    assert images.parent_name(tag) == name


def test_the_newest_n_parents_of_each_image_name_are_kept():
    """BR-BUILD-021: N is per image name, a count, newest first."""
    held = [
        _parent("a", "a3", 1),
        _parent("b", "b2", 2),
        _parent("a", "a2", 3),
        _parent("a", "a1", 4),
        _parent("b", "b1", 5),
    ]

    plan = prune.select_parents(held, 2)

    assert [image.short_id[:2] for image in plan.removals] == ["a1"]
    assert len(plan.kept) == 4


def test_nothing_is_removed_at_or_under_the_count():
    plan = prune.select_parents([_parent("a", "a1", 1), _parent("a", "a2", 2)], 2)

    assert plan.is_empty


def test_the_count_must_be_at_least_one():
    with pytest.raises(ValueError, match="at least 1"):
        prune.select_parents([], 0)


def test_the_listing_keeps_only_images_with_a_parent_tag(monkeypatch):
    """The engine's reference filter is a prefilter; the tag decides."""
    entries = [
        {"Id": "sha256:aa", "RepoTags": ["localhost/cairn-parent/x:1"], "Created": 2, "Size": 5},
        {"Id": "sha256:bb", "RepoTags": ["localhost/not-cairn-parent-x:1"], "Created": 3},
    ]

    def _run(command):
        out = "sha256:aa\nsha256:bb\n" if "--quiet" in command else json.dumps(entries)
        return type("R", (), {"stdout": out})()

    monkeypatch.setattr(images, "_run", _run)

    assert [image.image_id for image in images.inspect_parents("podman")] == ["sha256:aa"]


# --- leftover build-cache images (BR-CLI-018, ADR-088) ------------------------


def _leftover(name, minutes_old, *, tags=None):
    return images.LocalImage(
        image_id="sha256:" + name.ljust(64, "0"),
        tags=tags or (f"localhost/cairn-cache/{name}:builder",),
        created=datetime.now(UTC) - timedelta(minutes=minutes_old),
        size=6_000_000_000,
        labels={},
    )


@pytest.mark.parametrize(
    ("tag", "expected"),
    [
        ("localhost/cairn-cache/erpnext-v16:builder", True),
        ("cairn-cache/erpnext-v16:builder", True),
        ("cairn-cache/:builder", False),
        ("cairn-parent/erpnext-v16:0123456789ab", False),
        ("ghcr.io/acme/cairn-cache/x:1", False),
    ],
)
def test_only_a_cairn_cache_tag_names_a_leftover(tag, expected):
    assert images.is_legacy_cache_tag(tag) is expected


def test_every_leftover_is_removed_whether_or_not_retention_is_enabled():
    """BR-CLI-018: nothing refreshes them, so there is no count to keep."""
    plan = prune.with_legacy_cache(
        prune.PrunePlan(removals=(), kept=()), [_leftover("a", 1), _leftover("b", 2)]
    )

    assert len(plan.removals) == 2
    assert len(plan.legacy_cache) == 2
    assert not plan.is_empty


def test_the_report_names_leftovers_under_their_own_label_and_heading():
    plan = prune.with_legacy_cache(prune.PrunePlan(removals=(), kept=()), [_leftover("a", 1)])

    report = prune.render(plan, others=0)

    assert "old build cache" in report
    assert "earlier versions of cairn" in report


def test_the_listing_removes_only_images_whose_tags_are_all_cache_tags(monkeypatch):
    """An image with any other tag is something else's; removing it by id would take that tag."""
    entries = [
        {
            "Id": "sha256:aa",
            "RepoTags": ["localhost/cairn-cache/x:builder"],
            "Created": 2,
            "Size": 5,
        },
        {
            "Id": "sha256:bb",
            "RepoTags": ["localhost/cairn-cache/x:builder", "ghcr.io/acme/x:v1"],
            "Created": 3,
        },
    ]

    def _run(command):
        out = "sha256:aa\nsha256:bb\n" if "--quiet" in command else json.dumps(entries)
        return type("R", (), {"stdout": out})()

    monkeypatch.setattr(images, "_run", _run)

    assert [image.image_id for image in images.inspect_legacy_cache("podman")] == ["sha256:aa"]
