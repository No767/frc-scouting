"""Where scanned text comes from: an async iterator with one item per QR.

The scanner model and the laptop OS are unknown, so both modes exist and the rest of the
program cannot tell them apart.
"""

from collections.abc import AsyncIterator, Sequence


def split_scans(received: bytes) -> tuple[Sequence[str], bytes]:
    """Complete scans, and the unfinished rest.

    CR, LF and CRLF all end a scan and empty lines are dropped, so the scanner's
    line-ending setting does not matter, as long as it sends one.
    """
    # TODO: decode as UTF-8 with errors="backslashreplace". It never fails, and two
    #   differently damaged scans stay different records.
    raise NotImplementedError


def serial_scans(url: str, baudrate: int = 9600) -> AsyncIterator[str]:
    """Scans from a scanner in USB serial mode. Never ends.

    On unplug or any I/O error it drops the unfinished rest and reopens the port every
    second. Scans made while the port is closed are lost by the hardware; the operator
    sees no `Saved` line and scans again.
    """
    # TODO: serialx.open_serial_connection(url, baudrate=baudrate)
    raise NotImplementedError


def keyboard_scans() -> AsyncIterator[str]:
    """Scans from a scanner that types into this terminal, which must keep focus.

    Ends at end of input.
    """
    # TODO: a daemon thread reads the terminal, since Windows has no async stdin. Turn
    #   line mode off first: macOS cuts a typed line at 1024 bytes, and a scan with long
    #   notes can be longer. Restore the terminal on exit.
    raise NotImplementedError
