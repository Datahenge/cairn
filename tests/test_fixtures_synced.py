"""Tests for the fingerprint of the fixtures the database last received (BR-DEPLOY-028)."""

from __future__ import annotations

from cairn import fixtures_synced

LISTING = {"a/a/fixtures/x.json": "1" * 64, "frappe __version__": '__version__ = "16.20.0"'}


def test_a_fingerprint_does_not_depend_on_the_order_of_the_listing():
    reordered = dict(reversed(list(LISTING.items())))

    assert fixtures_synced.fingerprint(LISTING) == fixtures_synced.fingerprint(reordered)


def test_a_changed_file_a_new_file_or_a_new_version_changes_the_fingerprint():
    base = fixtures_synced.fingerprint(LISTING)

    assert fixtures_synced.fingerprint({**LISTING, "a/a/fixtures/x.json": "2" * 64}) != base
    assert fixtures_synced.fingerprint({**LISTING, "a/a/fixtures/y.json": "3" * 64}) != base
    assert (
        fixtures_synced.fingerprint({**LISTING, "frappe __version__": "__version__ = '16.21.0'"})
        != base
    )


def test_what_was_written_is_read_and_clear_forgets_it(tmp_path):
    path = tmp_path / "fixtures-synced"
    assert fixtures_synced.read(path) is None

    fixtures_synced.write("abc", path)
    assert fixtures_synced.read(path) == "abc"

    fixtures_synced.clear(path)
    assert fixtures_synced.read(path) is None


def test_a_location_that_cannot_be_written_means_nothing_remembered_not_a_failure(tmp_path):
    blocked = tmp_path / "blocked"
    blocked.write_text("a file, not a directory")

    fixtures_synced.write("abc", blocked / "fixtures-synced")

    assert fixtures_synced.read(blocked / "fixtures-synced") is None
