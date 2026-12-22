"""What a scan is. Pure: no I/O, no clock, and nothing here raises on bad input.

The scanned text is the record. Everything else is a reading of that text, recomputed
when needed and never stored, so a wrong reading is fixed by fixing this file.

This is the only module that knows the QR layout, the checksum format or how an id is
made. The layout is the contract with `toQrData` in web/src/routes/_scouting.tsx.
"""

from dataclasses import dataclass
from enum import Enum, StrEnum
from hashlib import sha256
from typing import NewType

RecordId = NewType("RecordId", str)
"""Lowercase hex SHA-256 of the exact scanned text, checksum field included."""

type Cell = str | int
"""A split-out value. Numbers are int so that Sheets receives numbers."""


class Flag(StrEnum):
    """Why a person should check this record later. Never a reason to drop it."""

    BAD_CHECKSUM = "bad checksum"
    WRONG_FIELD_COUNT = "wrong field count"
    UNREADABLE_FIELD = "unreadable field"


class Kind(Enum):
    TEXT = "text"
    TEAM = "team"
    """A number when it is all digits, otherwise text (`5507B`, or empty). Never flagged."""
    COUNT = "count"
    BIT = "bit"
    POSITION = "position"


FIELDS: tuple[tuple[str, Kind], ...] = (
    ("eventCode", Kind.TEXT),
    ("matchNumber", Kind.COUNT),
    ("position", Kind.POSITION),
    ("team", Kind.TEAM),
    ("scouterName", Kind.TEXT),
    ("autoCoralL1", Kind.COUNT),
    ("autoCoralL2", Kind.COUNT),
    ("autoCoralL3", Kind.COUNT),
    ("autoCoralL4", Kind.COUNT),
    ("teleCoralL1", Kind.COUNT),
    ("teleCoralL2", Kind.COUNT),
    ("teleCoralL3", Kind.COUNT),
    ("teleCoralL4", Kind.COUNT),
    ("endgame", Kind.TEXT),
    ("Not on Field", Kind.BIT),
    ("Stopped Moving", Kind.BIT),
    ("Dead <45s", Kind.BIT),
    ("Dead >45s", Kind.BIT),
    ("Floor Pickup Algae", Kind.BIT),
    ("Floor Pickup Coral", Kind.BIT),
    ("Holds Both Game Pieces", Kind.BIT),
    ("Slow Drive", Kind.BIT),
    ("Fast Drive", Kind.BIT),
    ("Bad Driving", Kind.BIT),
    ("Good Driving", Kind.BIT),
    ("Drops Game Pieces", Kind.BIT),
    ("Lots of Fouls", Kind.BIT),
    ("Tipped", Kind.BIT),
    ("Didn't Move", Kind.BIT),
    ("Broken", Kind.BIT),
    ("Played Defense", Kind.BIT),
    ("Received Defense", Kind.BIT),
    ("Yellow Card", Kind.BIT),
    ("notes", Kind.TEXT),
)
"""Name and kind of every QR field, in QR order. A new game season edits this table."""


class Position(StrEnum):
    R1 = "R1"
    R2 = "R2"
    R3 = "R3"
    B1 = "B1"
    B2 = "B2"
    B3 = "B3"


@dataclass(frozen=True, slots=True, order=True)
class Slot:
    """One scouter's seat in one match: the unit the operator looks for gaps in."""

    event: str
    match: int
    position: Position


@dataclass(frozen=True, slots=True)
class Scan:
    """A scanned text and its reading. Build one only with `interpret`."""

    id: RecordId
    text: str
    """Exactly as scanned, line ending removed. Never edited."""
    flags: tuple[Flag, ...]
    slot: Slot | None
    """None when the event, match or position cannot be read."""
    values: tuple[Cell, ...]
    """One per FIELDS entry, checksum excluded. Empty when the field count is wrong,
    because then no value can be trusted to sit under the right name."""


def record_id(text: str) -> RecordId:
    """Hashes the text as scanned: no strip, no normalising."""
    return RecordId(sha256(text.encode()).hexdigest())


def split_checksum(text: str) -> tuple[str, Flag | None]:
    """The data text and the checksum verdict. The one place that knows the format.

    Assumed format: the data text, a tab, then the CRC32 of the UTF-8 data text as 8 hex
    digits. A QR without the extra field is accepted and is not flagged.
    """
    # TODO: exactly len(FIELDS) + 1 fields -> split at the LAST tab, compare
    #   zlib.crc32(data.encode()) with the last field; mismatch -> BAD_CHECKSUM.
    #   Any other count -> (text, None); `interpret` flags the count.
    raise NotImplementedError


def interpret(text: str) -> Scan:
    """Read a scanned text. Total: every string yields a Scan, never an exception."""
    # TODO: data, verdict = split_checksum(text); fields = data.split("\t")
    #   wrong count -> WRONG_FIELD_COUNT and values=(); still try the slot.
    #   COUNT and BIT accept ASCII digits only: int() alone also takes "1_0" and " 7".
    #   A field that does not read stays as its original string and adds
    #   UNREADABLE_FIELD once.
    raise NotImplementedError
