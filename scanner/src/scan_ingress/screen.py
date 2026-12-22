"""Every word the operator sees. Pure."""

from collections.abc import Collection, Mapping

from .follower import Health
from .log import Coverage, DestinationName, Stored
from .record import Slot

NOT_SAVED = "NOT SAVED, scan again"


def slot_label(slot: Slot) -> str:
    """`QM14, Red 2`."""
    alliance = "Red" if slot.position[0] == "R" else "Blue"
    return f"QM{slot.match}, {alliance} {slot.position[1]}"


def scan_line(stored: Stored) -> str:
    """Needs a `Stored`, so "Saved" cannot be said before the commit."""
    if not stored.is_new:
        return "Already saved"
    return f"Saved: {slot_label(stored.scan.slot) if stored.scan.slot else 'match unreadable'}"


def gaps(
    coverage: Coverage, compared: Collection[DestinationName]
) -> Mapping[Slot, frozenset[DestinationName]]:
    """Seats to rescan from phones, and which destinations lack each one.

    Expected seats are matches 1 to the highest seen, per event, times six positions. A
    seat scanned on this laptop is never a gap, since it will be sent. Judged per
    destination, because destinations never feed each other. One that has not been
    compared yet is unknown, not empty, so it is left out.
    """
    raise NotImplementedError


def status_lines(
    coverage: Coverage,
    health: Mapping[DestinationName, Health],
    off: Mapping[DestinationName, str],
    now: float,
) -> tuple[str, ...]:
    """One line per destination, then the gaps."""
    raise NotImplementedError
