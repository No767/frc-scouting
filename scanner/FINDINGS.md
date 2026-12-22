# Scanner design findings

This document records how the design in [DESIGN.md](DESIGN.md) was chosen, what
was tested, and which sources it uses. `DESIGN.md` is the design. If the two
disagree, follow `DESIGN.md`.

## Candidates

Four designs were written separately from the same brief. An independent review
scored each one on six criteria, with 5 points for each.

| Design             | Shape                                                                        | Score |
| ------------------ | ---------------------------------------------------------------------------- | ----- |
| Log with followers | One SQLite log. Each destination follows it separately                       | 26    |
| Separate processes | One process for scanning and one for each destination, sharing a SQLite file | 23    |
| Pure core          | One function makes every decision, with a thin input and output layer        | 22    |
| Smallest shape     | The fewest files and classes                                                 | 16    |

The log with followers became the base. It had the fewest public functions and
the shortest path from a scan to a destination.

## Problems found in the base

| Problem                                                                       | Fix in the design                                         |
| ----------------------------------------------------------------------------- | --------------------------------------------------------- |
| A replacement laptop added a second Sheet row for a scan already in the Sheet | The Sheets sender reads the ID column before every append |
| An unexpected error in one sender stopped scanning                            | Each sender handles its own errors                        |
| One refused scan blocked every scan behind it                                 | The sender isolates the refused scan and sends the rest   |

## Parts taken from the other designs

| Design             | Part                                                                       |
| ------------------ | -------------------------------------------------------------------------- |
| Separate processes | The `held` table, which replaced three separate records of what was sent   |
| Separate processes | The ID column read before every append                                     |
| Separate processes | Sender errors that do not reach the scanner                                |
| Pure core          | Senders that can be tested without a clock or a network                    |
| Pure core          | Halving a refused batch                                                    |
| Pure core          | Reopening SQLite after a failed write, `fullfsync`, and the exclusive lock |
| Pure core          | Treating a 200 response with the wrong body as a failure                   |
| Pure core          | A missing list for each destination                                        |
| Smallest shape     | One table that defines the order and type of every QR field                |

## Rejected

| Option                               | Reason                                                                                              |
| ------------------------------------ | --------------------------------------------------------------------------------------------------- |
| Three processes                      | A laptop needs three terminals, and Docker on Windows and macOS complicates sharing the SQLite file |
| Every decision in one function       | 33 classes to learn, against 18 in the merged sketch                                                |
| Sent state in memory only            | After an offline restart, the program cannot count its unsent scans                                 |
| Compare and send as separate tasks   | A compare that starts before a send can mark that send as unsent                                    |
| A sent column for each destination   | Scanning and both senders write the same row                                                        |
| One position counter per destination | It cannot send the newest scan first or record a lost row                                           |

## Tests

A throwaway implementation was run against fake destinations. All 20 checks
passed. They covered these cases:

- A crash after a send and before the send was recorded
- A lost reply from Google Sheets
- A replacement laptop, before and after its first compare
- One destination down
- An unexpected error in one sender
- A failed SQLite write
- A refused scan
- A row deleted from the Sheet
- 300 random mixes of crashes, failed writes, failed sends, and deleted rows

In the random runs, every scan reported as saved reached the fake Sheet exactly
once. The throwaway implementation is not in this repository.

These were not tested: a real scanner, Google Sheets, the Litestar app, Windows,
macOS, Docker, or a power cut.

## Known limits

- If a Sheets append lands more than 5 seconds after it timed out, the raw tab
  can hold the same ID twice. Formulas that total the raw tab must count each ID
  once.
- Two laptops that scan the same QR code at the same time can also add it twice.

## Client library retries

| Library                 | Retries by default                                     |
| ----------------------- | ------------------------------------------------------ |
| `gspread-asyncio` 3.0.0 | Yes, without a limit, for 429, 5xx, and network errors |
| `gspread` 6.2.1         | No, unless `BackOffHTTPClient` is selected             |

The source is `ClientManager._call` in `gspread_asyncio/__init__.py`, and
`HTTPClient` and `BackOffHTTPClient` in `gspread/http_client.py`.

## SQLite library

| Library            | Async support            | Whole transaction in one call | Exits after a crash without closing |
| ------------------ | ------------------------ | ----------------------------- | ----------------------------------- |
| `apsw` 3.55.0.0    | `Connection.as_async()`  | `async_run()`                 | No                                  |
| `asqlite` 2.0.0    | Wraps Python's `sqlite3` | No public method              | Yes                                 |
| `aiosqlite` 0.22.1 | Wraps Python's `sqlite3` | No public method              | No                                  |

`apsw` was chosen for `async_run()`. It also includes its own SQLite, so every
laptop runs the same SQLite version.

When a second task rolled back its transaction on the shared connection, a scan
that was already reported as saved was lost with all three libraries. In a stress
test of 200 scans, `asqlite` without a lock kept 28. `apsw` with `async_run()` and
`asqlite` with an `asyncio.Lock` around every call each kept 200.

The `apsw` async mode is described in
[Concurrency & Async](https://rogerbinns.github.io/apsw/async.html).

## Command-line library

| Library              | Runs `async def` commands |
| -------------------- | ------------------------- |
| `cyclopts` 5.8.1     | Yes                       |
| `asyncclick` 8.4.2.1 | Yes, as a fork of `click` |
| `click` 8.5.1        | No                        |
| `typer` 0.29.5       | No                        |

`cyclopts` was chosen.

## Settings and secrets

This is the plan for how settings reach the program. It is not part of `DESIGN.md`.

- A config file holds the settings that are not secret.
- Each secret is a file in `/run/secrets`, the same way Docker secrets work.

The secrets are the Google credentials and the Litestar credentials.

## Research

| Design rule                               | Source                                                                                        |
| ----------------------------------------- | --------------------------------------------------------------------------------------------- |
| Set WAL and `synchronous=FULL` explicitly | Zheng et al., "Torturing Databases for Fun and Profit", OSDI 2014, pp. 459-460                |
| Set WAL and `synchronous=FULL` explicitly | Pillai et al., "All File Systems Are Not Created Equal", OSDI 2014, p. 443                    |
| Reopen SQLite after a failed write        | Rebello et al., "Can Applications Recover from fsync Failures?", USENIX ATC 2020, pp. 761-763 |
| Handle every reported error               | Yuan et al., "Simple Testing Can Prevent Most Critical Failures", OSDI 2014, p. 250           |
| Retry only in the sender                  | Bronson et al., "Metastable Failures in Distributed Systems", HotOS 2021, PDF pp. 2-4         |
| Protect the raw tab                       | Panko, "Spreadsheet Errors: What We Know. What We Think We Can Do.", EuSpRIG 2000, p. 5       |
