"""Wiring: read the settings, open the log, start one reader and one follower each."""

import asyncio
import os
from collections.abc import AsyncIterator, Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from .follower import Destination, Pace
from .log import DestinationName, ScanLog


@dataclass(frozen=True, slots=True)
class Config:
    log_path: Path
    serial_url: str | None
    """None means the scanner types like a keyboard."""
    destinations: tuple[Destination, ...]
    off: Mapping[DestinationName, str]
    """Destinations that are not running, and the setting that is missing or wrong. They
    show on screen; they never stop scanning."""
    pace: Pace = Pace()


def load_config(env: Mapping[str, str]) -> Config:
    """The only reader of SCAN_* variables. Total: a bad destination setting turns that
    destination off instead of raising."""
    raise NotImplementedError


async def ingest(scans: AsyncIterator[str], log: ScanLog, say: Callable[[str], None]) -> None:
    """Append, then speak. Nothing is said before `append` returns or raises."""
    # TODO: async for text in scans:
    #   try: say(scan_line(log.append(text)))
    #   except Exception: say(NOT_SAVED), record the traceback, keep reading.
    raise NotImplementedError


async def run(config: Config) -> None:
    """Run until cancelled or the scanner input ends."""
    # TODO: one TaskGroup with ingest, Follower.run per destination, and a task that
    #   prints status_lines(...) when they change. A failed coverage() read is shown and
    #   must not escape. When keyboard input ends, cancel the rest: unsent scans stay in
    #   the log for the next start.
    raise NotImplementedError


def main() -> None:
    asyncio.run(run(load_config(os.environ)))
