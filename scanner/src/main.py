from __future__ import annotations

import asyncio
import dataclasses
import logging
import signal
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Literal, Optional, Self

import apsw
import apsw.bestpractice
import msgspec
import serialx
from apsw.ext import DataClassRowFactory
from blake3 import blake3
from cyclopts import App, Parameter, validators
from google.auth.exceptions import RefreshError, TransportError
from rich.logging import RichHandler

from utils.db import Transaction, connect
from utils.sheets import SheetClient

try:
    from uvloop import run
except ImportError:
    from asyncio import run

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from types import TracebackType


CONFIG_PATH = Path(sys.prefix).with_name("config.yml")
DATABASE_PATH = Path(sys.prefix).with_name("scans.db")


### Structs


class Coral(msgspec.Struct, frozen=True):
    L4: int = 0
    L3: int = 0
    L2: int = 0
    L1: int = 0


class ScoutingMeta(msgspec.Struct, frozen=True, rename="camel"):
    scouter_name: str
    event_code: str
    match_number: int
    position: Literal["R1", "R2", "R3", "B1", "B2", "B3"]
    team: str


class ScoutingForm(msgspec.Struct, frozen=True, rename="camel"):
    start: ScoutingMeta
    auto_coral: Coral
    tele_coral: Coral
    endgame: str
    remarks: list[str] = msgspec.field(name="comments")
    notes: str


class ScanRecord(msgspec.Struct, frozen=True):
    id: int
    scan_key: str
    scouter_name: str
    event_code: str
    match_number: int
    position: Literal["R1", "R2", "R3", "B1", "B2", "B3"]
    team: str
    auto_coral: Coral
    tele_coral: Coral
    endgame: str
    notes: str
    remarks: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {f: getattr(self, f) for f in self.__struct_fields__}


### App configs


class ServiceAccount(msgspec.Struct, frozen=True):
    client_email: str
    private_key: str

    @classmethod
    def load_from_file(cls, path: Optional[Path]) -> Optional[ServiceAccount]:
        if not path:
            return None

        with path.open("rb") as f:
            return msgspec.json.decode(f.read(), type=ServiceAccount)


class ScannerConfig(msgspec.Struct, frozen=True):
    serial_port: str
    spreadsheet_key: str
    tab_name: str

    @classmethod
    def load_from_file(cls, path: Optional[Path]) -> ScannerConfig:
        if not path:
            msg = "Config file not found"
            raise FileNotFoundError(msg)

        with path.open("rb") as f:
            return msgspec.yaml.decode(f.read(), type=ScannerConfig)


### Application core utilities


class AppLogger:
    def __init__(self) -> None:
        self.root = logging.getLogger("scanner")
        self.root.setLevel(logging.INFO)
        self.root.propagate = False

    def _get_formatter(self) -> logging.Formatter:
        return logging.Formatter("%(message)s")

    def __enter__(self) -> logging.Logger:
        handler = RichHandler(
            show_path=False,
            omit_repeated_times=False,
            log_time_format="[%Y-%m-%d %H:%M:%S]",
        )
        handler.setFormatter(self._get_formatter())

        self.root.addHandler(handler)

        return self.root

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        handlers = self.root.handlers[:]

        for handler in handlers:
            handler.close()
            self.root.removeHandler(handler)


class KeyboardInterruptHandler:
    def __init__(self, core: ScannerCore) -> None:
        self.core = core
        self._task: Optional[asyncio.Task] = None

    def __call__(self, *args: Any) -> None:  # ruff: ignore[ANN401]
        if self._task:
            raise KeyboardInterrupt
        self._task = self.core.loop.create_task(self.core.serial.close())


### Dispatcher and core


class ScanDispatcher:
    def __init__(self, sheet: SheetClient, path: Path) -> None:
        self.sheet = sheet
        self.path = path
        self.queue: asyncio.Queue[tuple[str, ScoutingForm]] = asyncio.Queue()

        self._factory = DataClassRowFactory(dataclass_kwargs={"frozen": True})

    async def __aenter__(self) -> Self:
        async with connect(self.path) as connection:
            if not await connection.table_exists("main", "scans"):
                msg = "The scans table is missing, run Atlas first"
                raise RuntimeError(msg)

        self.task = asyncio.create_task(self._dispatch_loop())
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.task.cancel()
        await asyncio.wait([self.task])
        del self.task

    async def _dispatch_loop(self) -> None:
        def _scan_record(
            cursor: apsw.Cursor, row: apsw.SQLiteValues
        ) -> dict[str, object]:
            scan = self._factory(cursor, row)

            return {
                **dataclasses.asdict(scan),
                "auto_coral": apsw.jsonb_decode(scan.auto_coral),
                "tele_coral": apsw.jsonb_decode(scan.tele_coral),
                "remarks": apsw.jsonb_decode(scan.remarks),
            }

        query = """
        SELECT scans.id, scan_key, scouter_name, event_code, match_number, position, team,
            auto_coral, tele_coral, endgame, notes,
            jsonb_group_array(remark) FILTER (WHERE remark IS NOT NULL) AS remarks
        FROM scans
        LEFT JOIN scan_remarks ON scan_remarks.scan_id = scans.id
        WHERE NOT synced
        GROUP BY scans.id
        """

        while True:
            try:
                async with connect(self.path) as connection:
                    connection.row_trace = _scan_record

                    cursor = await connection.execute(query)
                    records = await cursor.fetchall()

                    scans = msgspec.convert(records, type=list[ScanRecord])

                    if scans:
                        await self.sheet.send(scans)

                        tr = Transaction(connection)
                        await tr.start()

                        try:
                            await connection.executemany(
                                "UPDATE scans SET synced = TRUE WHERE id = ?",
                                [(scan.id,) for scan in scans],
                            )
                        except apsw.BusyError:
                            await tr.rollback()
                            msg = "Unable to mark the scans as synced"
                            raise RuntimeError(msg)
                        else:
                            await tr.commit()

                        logger.info("Sent %s scans to Google Sheets", len(scans))
            except (RuntimeError, IndexError, TransportError, RefreshError):
                logger.warning(
                    "Unable to send the scans, trying again on the next scan",
                )

            await self.queue.get()


class ScannerCore:
    loop: asyncio.AbstractEventLoop

    def __init__(self, config: ScannerConfig) -> None:
        self.serial = serialx.async_serial_for_url(config.serial_port, baudrate=9600)

        self.decoder = msgspec.json.Decoder(type=ScoutingForm)

    async def __aenter__(self) -> Self:
        self.loop = asyncio.get_running_loop()

        await self.serial.open()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.serial.close()

    async def scan(self) -> AsyncIterator[ScoutingForm]:
        async for data in self.serial._require_reader():
            try:
                yield self.decoder.decode(data)
            except msgspec.DecodeError:
                logger.exception("Unable to read the scan, scan it again")


config = ScannerConfig.load_from_file(CONFIG_PATH)
app = App(name="scanner")


@app.default
async def main(
    *,
    database_path: Annotated[
        Path,
        Parameter(
            env_var="DATABASE_PATH",
            validator=validators.Path(exists=True, dir_okay=False),
        ),
    ] = DATABASE_PATH,
    service_account_file: Annotated[
        Optional[Path],
        Parameter(
            env_var="SERVICE_ACCOUNT_FILE",
            validator=validators.Path(exists=True, dir_okay=False),
        ),
    ] = None,
) -> None:
    query = """
    INSERT INTO scans (
        scan_key, scouter_name, event_code, match_number, position, team,
        auto_coral, tele_coral, endgame, notes
    )
    VALUES (?, ?, ?, ?, ?, ?, jsonb(?), jsonb(?), ?, ?)
    ON CONFLICT (scan_key) DO NOTHING
    RETURNING id
    """

    async with (
        SheetClient(
            config.spreadsheet_key,
            config.tab_name,
            credentials=ServiceAccount.load_from_file(service_account_file),
        ) as sheets,
        ScannerCore(config) as scanner,
        ScanDispatcher(sheets, database_path) as dispatcher,
    ):
        # See: https://github.com/python/cpython/issues/137863#issuecomment-3194171852
        if sys.platform == "win32":
            signal.signal(signal.SIGTERM, KeyboardInterruptHandler(scanner))
            signal.signal(signal.SIGINT, KeyboardInterruptHandler(scanner))
        else:
            scanner.loop.add_signal_handler(
                signal.SIGTERM, KeyboardInterruptHandler(scanner)
            )
            scanner.loop.add_signal_handler(
                signal.SIGINT, KeyboardInterruptHandler(scanner)
            )

        apsw.bestpractice.apply(
            (
                apsw.bestpractice.connection_busy_timeout,
                apsw.bestpractice.connection_wal,
                apsw.bestpractice.connection_dqs,
                apsw.bestpractice.connection_recursive_triggers,
                apsw.bestpractice.library_logging,
            )
        )
        encoder = msgspec.json.Encoder()

        logger.info("Waiting for incoming scans")

        async for data in scanner.scan():
            scan_key = blake3(encoder.encode(data)).hexdigest()

            async with connect(database_path) as connection:
                tr = Transaction(connection)
                await tr.start()

                try:
                    cursor = await connection.execute(
                        query,
                        (
                            scan_key,
                            data.start.scouter_name,
                            data.start.event_code,
                            data.start.match_number,
                            data.start.position,
                            data.start.team,
                            encoder.encode(data.auto_coral),
                            encoder.encode(data.tele_coral),
                            data.endgame,
                            data.notes,
                        ),
                    )

                    # No, this is correct
                    # See: https://github.com/rogerbinns/apsw/blob/8a467481e508c933ccd64c08670bc3bb75db005d/src/cursor.c#L2520
                    scan_id = await cursor.get
                    if scan_id:
                        await connection.executemany(
                            "INSERT INTO scan_remarks (scan_id, remark) VALUES (?, ?)",
                            [(scan_id, remark) for remark in data.remarks],
                        )

                except apsw.ConstraintError:
                    await tr.rollback()

                    msg = "Unable to save the scan"
                    raise RuntimeError(msg)
                except apsw.BusyError:
                    await tr.rollback()

                    logger.exception(
                        "The database is locked, scan match %s again",
                        data.start.match_number,
                    )
                else:
                    await tr.commit()

                    dispatcher.queue.put_nowait((scan_key, data))


if __name__ == "__main__":
    with AppLogger() as logger:
        run(app.run_async())
