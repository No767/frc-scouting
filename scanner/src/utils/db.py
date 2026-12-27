from pathlib import Path
from types import TracebackType

import apsw

BUSY_TIMEOUT = 5000


class Transaction:
    def __init__(self, connection: apsw.AsyncConnection) -> None:
        self.connection = connection

    async def start(self) -> None:
        await self.connection.execute("BEGIN")

    async def commit(self) -> None:
        await self.connection.execute("COMMIT")

    async def rollback(self) -> None:
        await self.connection.execute("ROLLBACK")


class connect:
    def __init__(self, database_path: Path) -> None:
        self._database_path = database_path

    async def __aenter__(self) -> apsw.AsyncConnection:
        self.connection = await apsw.Connection.as_async(str(self._database_path))

        try:
            await self.connection.pragma("foreign_keys", True)
            await self.connection.pragma("busy_timeout", BUSY_TIMEOUT)
            await self.connection.pragma("synchronous", "EXTRA")
        except apsw.Error:
            await self.connection.aclose()

            msg = f"Unable to open {self._database_path}"
            raise RuntimeError(msg)
        else:
            return self.connection

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.connection.aclose()
