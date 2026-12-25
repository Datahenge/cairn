"""Which fixtures the database last received (`BR-DEPLOY-028`, `ADR-084`).

A migrate that leaves the fixture sync out is safe only if the database already holds the new
image's fixtures. The running image cannot say so: after a failed pass it may hold fixtures that
never reached the database. This module remembers a fingerprint of the fixture files that a
migrate last finished with, so the next pass can compare the new image against that.

The entry is cleared just before every migrate and written only after one succeeds, so a failed
migrate leaves nothing to compare with, and the next pass runs the full migrate. ``/run`` is
tmpfs, so a reboot clears it and the first pass afterwards also runs the full migrate. Every read
and write is best effort: an entry that cannot be read or written means the full migrate, never
a failed pass.
"""

from __future__ import annotations

import contextlib
import hashlib
from pathlib import Path

#: Where the fingerprint is kept. ``/run`` is tmpfs, so a reboot starts afresh.
STATE_PATH = Path("/run/cairn/fixtures-synced")


def fingerprint(listing: dict[str, str]) -> str:
    """A digest of a fixture listing: every file's path and hash, and Frappe's version line."""
    lines = (f"{path}\t{digest}" for path, digest in sorted(listing.items()))
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def read(path: Path | None = None) -> str | None:
    """The fingerprint the last successful migrate finished with, or None."""
    try:
        text = (path or STATE_PATH).read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return text or None


def write(value: str, path: Path | None = None) -> None:
    """Remember *value*, best effort."""
    target = path or STATE_PATH
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(value, encoding="utf-8")
    except OSError:
        pass


def clear(path: Path | None = None) -> None:
    """Forget the fingerprint: the database is about to change."""
    with contextlib.suppress(OSError):
        (path or STATE_PATH).unlink(missing_ok=True)
