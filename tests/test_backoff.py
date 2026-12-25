"""Tests for the back-off after a failed converge (BR-DEPLOY-027, ADR-083)."""

from __future__ import annotations

from cairn import backoff

DIGEST = "sha256:" + "a" * 64
OTHER = "sha256:" + "b" * 64
T0 = 1_800_000_000.0


def test_nothing_remembered_means_no_wait():
    assert backoff.waiting(DIGEST, now=T0) is None


def test_the_schedule_is_1_5_15_then_60_minutes():
    """BR-DEPLOY-027: each further failure of one digest waits longer, up to an hour."""
    waits = []
    for attempt in range(6):
        failure = backoff.remember_failure(DIGEST, "migrate failed", now=T0 + attempt)
        waits.append((failure.retry_at - failure.failed_at) / 60)

    assert waits == [1, 5, 15, 60, 60, 60]


def test_the_same_digest_waits_until_its_time():
    backoff.remember_failure(DIGEST, "migrate failed", now=T0)

    assert backoff.waiting(DIGEST, now=T0 + 59) is not None
    assert backoff.waiting(DIGEST, now=T0 + 60) is None


def test_a_different_digest_never_waits():
    """Pushing a fix is the operator's answer, and it goes ahead at once."""
    backoff.remember_failure(DIGEST, "migrate failed", now=T0)

    assert backoff.waiting(OTHER, now=T0 + 1) is None


def test_a_different_digest_failing_starts_its_own_count():
    backoff.remember_failure(DIGEST, "migrate failed", now=T0)
    backoff.remember_failure(DIGEST, "migrate failed", now=T0)

    assert backoff.remember_failure(OTHER, "health timeout", now=T0).attempts == 1


def test_clear_forgets():
    backoff.remember_failure(DIGEST, "migrate failed", now=T0)

    backoff.clear()

    assert backoff.waiting(DIGEST, now=T0) is None


def test_an_unreadable_entry_means_no_wait(tmp_path):
    """Best effort: a damaged entry must never stop a converge."""
    backoff.STATE_PATH.write_text("{not json", encoding="utf-8")

    assert backoff.read() is None
    assert backoff.waiting(DIGEST, now=T0) is None


def test_an_unwritable_location_never_raises(tmp_path):
    blocked = tmp_path / "a-file"
    blocked.write_text("", encoding="utf-8")

    failure = backoff.remember_failure(DIGEST, "x", now=T0, path=blocked / "failed-digest")

    assert failure.attempts == 1


def test_the_waiting_message_says_what_failed_and_how_to_go_on():
    failure = backoff.remember_failure(DIGEST, "Failed while running bench migrate", now=T0)

    message = backoff.describe(failure)

    assert DIGEST in message
    assert "Failed while running bench migrate" in message
    assert "once" in message
    assert "--retry-now" in message


def test_a_state_file_with_a_non_finite_number_means_no_wait(tmp_path):
    """A damaged entry must never fail a pass, or hold a digest back for ever."""
    path = tmp_path / "failed-digest"
    for text in (
        '{"digest": "d", "failed_at": 1, "attempts": Infinity}',
        '{"digest": "d", "failed_at": Infinity, "attempts": 1}',
        '{"digest": "d", "failed_at": NaN, "attempts": 1}',
    ):
        path.write_text(text, encoding="utf-8")

        assert backoff.read(path) is None
        assert backoff.waiting("d", now=T0, path=path) is None


def test_a_clock_that_stepped_back_does_not_lengthen_the_wait(tmp_path):
    """The failure is stamped in the future of a corrected clock: count from now instead."""
    path = tmp_path / "failed-digest"
    backoff.remember_failure(DIGEST, "migrate failed", now=T0 + 3600, path=path)

    waiting = backoff.waiting(DIGEST, now=T0, path=path)

    assert waiting is not None
    assert waiting.retry_at == T0 + 60  # the 1 minute wait, from now
    assert backoff.waiting(DIGEST, now=T0 + 61, path=path) is None
