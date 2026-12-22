"""The scan log: the only stored state, and the deep module of the design.

    scans(seq INTEGER PRIMARY KEY, id TEXT NOT NULL UNIQUE, text TEXT NOT NULL)
        Append-only. Nothing in this file updates or deletes a scan.
    held(destination TEXT, id TEXT, text TEXT NOT NULL, PRIMARY KEY (destination, id))
        What each destination holds, as far as this laptop knows, including records this
        laptop never scanned.

A scan is unsent to D when (D, id) is not in `held`. Sent, unsent, "lost by the Sheet"
and "already there before this laptop existed" are all that one fact.

Ownership: `append` is the only writer of `scans`. Rows for destination D in `held` are
written only by D's follower. No two actors write the same row.

Threading: one connection, called directly on the event loop. Each call is one small
transaction, so there is no lock. The cost is one disk sync of stall per write, while the
OS buffers the scanner.

The file is disposable. A missing or empty file is a normal start.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import NewType

from .record import RecordId, Scan, Slot

DestinationName = NewType("DestinationName", str)


class LogError(Exception):
    """The database call failed and was rolled back. Nothing may be assumed saved."""


@dataclass(frozen=True, slots=True)
class Stored:
    """The scan is on disk. Only `ScanLog.append` builds this, after COMMIT returns."""

    scan: Scan
    is_new: bool


@dataclass(frozen=True, slots=True)
class Coverage:
    """Which seats have a record, here and at each destination."""

    scanned: frozenset[Slot]
    held: Mapping[DestinationName, frozenset[Slot]]
    waiting: Mapping[DestinationName, int]


class ScanLog:
    """Durable, deduplicating log of scans plus what each destination holds."""

    def __init__(self, path: Path) -> None:
        """Raises LogError if the file cannot be opened with the settings below, or if a
        second copy of the program already has it."""
        # TODO, in this order, reading each setting back and refusing a wrong answer:
        #   PRAGMA locking_mode=EXCLUSIVE   a second copy fails here with "locked"
        #   PRAGMA journal_mode=WAL
        #   PRAGMA synchronous=FULL
        #   PRAGMA fullfsync=ON             macOS: a plain fsync may stop at the drive cache
        #   CREATE TABLE IF NOT EXISTS ...
        raise NotImplementedError

    def append(self, text: str) -> Stored:
        """Make one scan durable. Returns only after COMMIT succeeded, else LogError.

        Idempotent: the same text again writes nothing and returns is_new=False.
        """
        # TODO: INSERT ... ON CONFLICT(id) DO NOTHING; COMMIT; is_new = rowcount == 1
        #   Any sqlite3.Error: roll back, close, and reopen on the next call. After a
        #   failed sync the old connection can show a row that is not on disk, and a
        #   rescan would then be told "Already saved". So after such a reopen, run
        #   PRAGMA wal_checkpoint(TRUNCATE) and require it to succeed first.
        raise NotImplementedError

    def unsent(
        self, destination: DestinationName, limit: int, skip: Collection[RecordId]
    ) -> Sequence[Scan]:
        """Newest first, so the current match goes before old backlog."""
        raise NotImplementedError

    def mark_held(self, destination: DestinationName, scans: Sequence[Scan]) -> None:
        """Call only after the destination confirmed. Safe to repeat."""
        raise NotImplementedError

    def replace_held(self, destination: DestinationName, held: Mapping[RecordId, str]) -> None:
        """Make this destination's rows equal to its full inventory, in one transaction.

        A scan the destination lost becomes unsent again. A record this laptop never
        scanned is learned. Never pass a partial inventory.
        """
        raise NotImplementedError

    def coverage(self, destinations: Collection[DestinationName]) -> Coverage:
        """One entry per named destination, even if it holds nothing yet. Slots are read
        from the texts with `interpret`, not stored."""
        raise NotImplementedError

    def close(self) -> None:
        raise NotImplementedError
