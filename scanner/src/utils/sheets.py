from __future__ import annotations

import itertools
from typing import (
    TYPE_CHECKING,
    Any,
    ClassVar,
    Optional,
    Self,
    TypedDict,
    Unpack,
)
from urllib.parse import quote

import google.auth
import msgspec
from google.auth.aio.transport.sessions import AsyncAuthorizedSession
from google.oauth2.service_account import Credentials
from yarl import URL

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
    from ssl import SSLContext
    from types import TracebackType

    from aiohttp import (
        BasicAuth,
        ClientMiddlewareType,
        ClientResponse,
        ClientTimeout,
        Fingerprint,
        UploadTracker,
    )
    from aiohttp.typedefs import LooseCookies, LooseHeaders, Query, StrOrURL
    from google.auth.aio.transport import Response
    from google.auth.credentials import Credentials as AuthCredentials

    from main import ScanRecord, ServiceAccount

AUTH_URL = "https://oauth2.googleapis.com/token"
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
REMARKS = (
    "Not on Field",
    "Stopped Moving",
    "Dead <45s",
    "Dead >45s",
    "Floor Pickup Algae",
    "Floor Pickup Coral",
    "Holds Both Game Pieces",
    "Slow Drive",
    "Fast Drive",
    "Bad Driving",
    "Good Driving",
    "Drops Game Pieces",
    "Lots of Fouls",
    "Tipped",
    "Didn't Move",
    "Broken",
    "Played Defense",
    "Received Defense",
    "Yellow Card",
)

### Structs


class _RequestOptions(TypedDict, total=False):
    params: Query
    data: bytes | None
    json: Any
    cookies: LooseCookies | None
    headers: Mapping[str, str] | None
    skip_auto_headers: Iterable[str] | None
    auth: BasicAuth | None
    allow_redirects: bool
    max_redirects: int
    compress: str | bool | None
    chunked: bool | None
    expect100: bool
    raise_for_status: bool | Callable[[ClientResponse], Awaitable[None]] | None
    read_until_eof: bool
    proxy: StrOrURL | None
    proxy_auth: BasicAuth | None
    timeout: float | ClientTimeout
    ssl: SSLContext | bool | Fingerprint
    server_hostname: str | None
    proxy_headers: LooseHeaders | None
    trace_request_ctx: object
    read_bufsize: int | None
    auto_decompress: bool | None
    max_line_size: int | None
    max_field_size: int | None
    max_headers: int | None
    middlewares: Sequence[ClientMiddlewareType] | None
    upload_tracker: UploadTracker | None


class SheetRecords(msgspec.Struct):
    records: list[list[str]] = msgspec.field(default=[], name="values")


### Route handling


class Route:
    BASE: ClassVar[URL] = URL("https://sheets.googleapis.com/v4/spreadsheets")

    def __init__(self, method: str, path: str, **parameters: str) -> None:
        self.method = method

        if parameters:
            path = path.format_map(
                {k: quote(v, safe="") for k, v in parameters.items()}
            )

        self.url = self.BASE.joinpath(path, encoded=True)


### Client logic


class SheetClient:
    credentials: AuthCredentials
    session: AsyncAuthorizedSession

    def __init__(
        self,
        spreadsheet_key: str,
        tab_name: str,
        *,
        credentials: Optional[ServiceAccount],
    ) -> None:
        self.spreadsheet_key = spreadsheet_key
        self.tab_name = tab_name
        self.decoder = msgspec.json.Decoder(type=SheetRecords)

        if credentials:
            self.credentials = Credentials.from_service_account_info(
                {
                    "client_email": credentials.client_email,
                    "private_key": credentials.private_key,
                    "token_uri": AUTH_URL,
                },
                scopes=SCOPES,
            )
        else:
            self.credentials, _ = google.auth.default(scopes=SCOPES)

    async def __aenter__(self) -> Self:
        self.session = AsyncAuthorizedSession(self.credentials)
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.session.close()

    async def _request(
        self, route: Route, **kwargs: Unpack[_RequestOptions]
    ) -> Response:
        return await self.session.request(
            route.method, str(route.url), total_attempts=1, **kwargs
        )

    async def send(self, data: list[ScanRecord]) -> None:
        route = Route(
            "GET",
            "{spreadsheet_key}/values/{range}",
            spreadsheet_key=self.spreadsheet_key,
            range=self.tab_name,
        )
        append_route = Route(
            "POST",
            "{spreadsheet_key}/values/{range}:append",
            spreadsheet_key=self.spreadsheet_key,
            range=f"{self.tab_name}!A1",
        )

        response = await self._request(route)

        sheet_range = self.decoder.decode(await response.read())
        sheet_headers = sheet_range.records[0]
        scan_keys = set(itertools.chain.from_iterable(sheet_range.records))

        rows = [
            {
                "Scan Key": scan.scan_key,
                "Event Code": scan.event_code,
                "Match #": scan.match_number,
                "Color & Pos": scan.position,
                "Team #": scan.team,
                "Auto L4": scan.auto_coral.L4,
                "Auto L3": scan.auto_coral.L3,
                "Auto L2": scan.auto_coral.L2,
                "Auto L1": scan.auto_coral.L1,
                "Teleop L4": scan.tele_coral.L4,
                "Teleop L3": scan.tele_coral.L3,
                "Teleop L2": scan.tele_coral.L2,
                "Teleop L1": scan.tele_coral.L1,
                "Climb": scan.endgame,
                **{remark: remark in scan.remarks for remark in REMARKS},
                "Additional Notes": scan.notes,
                "Scouter Name": scan.scouter_name,
            }
            for scan in data
            if scan.scan_key not in scan_keys
        ]

        await self._request(
            append_route,
            params={"valueInputOption": "RAW", "insertDataOption": "INSERT_ROWS"},
            json={
                "values": [
                    [row.get(header) for header in sheet_headers] for row in rows
                ]
            },
        )
