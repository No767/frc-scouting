"""The two destinations. Wire formats, client libraries and credentials stop here."""

from collections.abc import Mapping, Sequence
from pathlib import Path

from .log import DestinationName
from .record import Cell, RecordId, Scan


def sheet_row(scan: Scan) -> list[Cell]:
    """The raw tab, column by column: hash, exact text, flags, then the split values."""
    return [scan.id, scan.text, "; ".join(scan.flags), *scan.values]


class SheetsDestination:
    """The protected raw tab of one spreadsheet.

    Uses plain `gspread` in a worker thread. Its default client does not retry, and
    `gspread-asyncio` retries forever unless subclassed.
    """

    name = DestinationName("sheets")

    def __init__(
        self, spreadsheet_id: str, tab: str, credentials: Path, timeout_s: float = 15.0
    ) -> None:
        self._spreadsheet_id = spreadsheet_id
        self._tab = tab
        self._credentials = credentials
        self._timeout_s = timeout_s

    async def deliver(self, scans: Sequence[Scan]) -> None:
        """Reads the hash column before EVERY append, because an append always adds rows.

        A timeout, a crash and a replacement laptop all take this same path, so there is
        no "maybe sent" state to store.
        """
        # TODO, in one asyncio.to_thread call:
        #   present = set(column A)
        #   rows = [sheet_row(s) for s in reversed(scans) if s.id not in present]
        #   if rows: ONE append_rows(rows, value_input_option="RAW")
        #   Fewer rows reported than sent -> DeliveryError.
        #   400 from the append -> Refused. Everything else, including any error from the
        #   read, a missing credentials file and a timeout -> DeliveryError.
        raise NotImplementedError

    async def inventory(self) -> Mapping[RecordId, str]:
        # TODO: one read of columns A and B. A repeated id counts once.
        raise NotImplementedError


class LitestarDestination:
    """The Litestar API. It ignores ids it already has, so `deliver` just posts.

    Assumed contract, to be agreed when that app is designed:
        POST /scans  [{id, text, flags, values: {field name: value}}] -> {"saved": [id]}
        GET  /scans  -> [{id, text}]
    """

    name = DestinationName("litestar")

    def __init__(self, base_url: str, token: str, timeout_s: float = 10.0) -> None:
        self._base_url = base_url
        self._token = token
        self._timeout_s = timeout_s

    async def deliver(self, scans: Sequence[Scan]) -> None:
        # TODO: `values` is dict(zip(names in FIELDS, scan.values)), so the API never
        #   needs to know the QR layout.
        #   400, 413 or 422 -> Refused. Success only when the body lists every id as
        #   saved: venue Wi-Fi login pages also answer 200. Everything else ->
        #   DeliveryError.
        raise NotImplementedError

    async def inventory(self) -> Mapping[RecordId, str]:
        raise NotImplementedError
