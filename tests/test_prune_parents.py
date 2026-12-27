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
