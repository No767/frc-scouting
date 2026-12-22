"""A follower keeps one destination caught up with the log. One task per destination.

It owns every decision about when to talk to its destination: pacing, batch size, retry
delay and the once-a-minute compare. It is the only layer that retries.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from .log import DestinationName, ScanLog
from .record import RecordId, Scan


class DeliveryError(Exception):
    """The attempt failed or its outcome is unknown. The records stay unsent."""


class Refused(DeliveryError):
    """The destination answered that the content of this batch is unacceptable. Not for
    bad credentials, a wrong address or a rate limit: those are plain DeliveryError."""


class Destination(Protocol):
    """A place that receives every record. Implementations hide all wire detail.

    Each call is one attempt that must end by itself within a finite time: no retry, no
    sleep. The caller sets no deadline of its own, because cancelling a write does not
    stop it from landing. Constructors do no I/O.
    """

    @property
    def name(self) -> DestinationName: ...

    async def deliver(self, scans: Sequence[Scan]) -> None:
        """Return only once the destination holds every scan, else raise DeliveryError.

        Must be safe to repeat after a timeout, a crash or a laptop swap. How to avoid a
        second copy is the destination's own business.
        """
        ...

    async def inventory(self) -> Mapping[RecordId, str]:
        """Every record held, id to scanned text. The complete list, or DeliveryError."""
        ...


@dataclass(frozen=True, slots=True)
class Pace:
    batch_every_s: float = 2.0
    batch_size: int = 50
    compare_every_s: float = 60.0
    first_retry_s: float = 5.0
    """Long enough for a write that timed out to become visible before the next attempt
    looks for it."""
    max_retry_s: float = 60.0


@dataclass(frozen=True, slots=True)
class Health:
    """For the operator screen. In memory only: losing it costs nothing."""

    compared_at: float | None
    """Monotonic time of the last good compare. None: `held` may be incomplete."""
    refused: int
    trouble: str | None
    """The last failure in words. None once a send or a compare has succeeded since."""


def retry_delay(failures: int, pace: Pace) -> float:
    return min(pace.max_retry_s, pace.first_retry_s * 2.0 ** min(failures - 1, 10))


class Follower:
    """The only writer of its destination's rows in the log."""

    def __init__(self, log: ScanLog, destination: Destination, pace: Pace) -> None:
        raise NotImplementedError

    @property
    def health(self) -> Health:
        raise NotImplementedError

    async def turn(self, now: float) -> float:
        """Compare if due, then send one batch. Returns the seconds to wait.

        Never raises, whatever the destination, the log or a bug in either does, so a
        broken sender cannot stop the scanner or the other sender. Tests call this
        directly with a made-up `now`; no clock or network is needed.
        """
        # TODO: the two parts fail separately, so a broken compare never stops sending.
        #   compare, if now >= compare_at:
        #       compare_at = now + compare_every_s; refused.clear()
        #       log.replace_held(name, await destination.inventory())
        #       Exception -> note the trouble and carry on
        #   send:
        #       batch = log.unsent(name, limit, skip=refused); empty -> batch_every_s
        #       await destination.deliver(batch); log.mark_held(name, batch)
        #         -> failures = 0; limit doubles back up to batch_size; batch_every_s
        #       Refused, batch > 1 -> limit = len(batch) // 2; batch_every_s
        #       Refused, batch of 1 -> add to refused, so it cannot starve the rest;
        #                              it is still unsent, and retried after a compare
        #       Exception -> failures += 1; retry_delay(failures)
        # Crash or LogError between deliver and mark_held: delivered again, which the
        # Destination contract makes harmless. Compare and send share this one task, so a
        # compare can never undo a mark from a send in flight.
        raise NotImplementedError

    async def run(self) -> None:
        """`turn`, sleep, forever. Cancel at any point to stop."""
        raise NotImplementedError
