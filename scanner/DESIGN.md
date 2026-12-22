# Scanner ingress: one log, one follower per destination

This is a design sketch. The types and signatures are real, and most bodies raise `NotImplementedError`.

## Problem

Six QR scans arrive in a burst from a wired scanner. Each must be on disk before the operator is told it is saved, and must then reach a Google Sheet and a Litestar API independently. The network, either destination or the whole laptop can fail at any moment. A Sheets append always adds rows, so it cannot be blindly repeated, and a timeout does not say whether the write landed. Raw scans are never corrected or rejected. The SQLite file is disposable. The scanner mode, laptop OS and checksum format are still open, so each may touch only one module.

## Usage

The operator runs one command and watches one line per scan:

```text
$ uv run scan-ingress
Saved: QM14, Red 2
Already saved
NOT SAVED, scan again
sheets: 6 waiting, timed out, next try in 10 s
litestar: all sent, compared 20 s ago
rescan from phones: QM3, Blue 1 (sheets, litestar)
```

Settings come from `SCAN_*` environment variables. Without a serial port setting, the scanner is expected to type into the terminal.

The call sites that make up the program:

```python
# reader (app.ingest): on disk first, then speak
say(scan_line(log.append(text)))

# follower (follower.Follower.turn), one task per destination
batch = log.unsent(name, limit, skip=refused)      # newest first
await destination.deliver(batch)                   # safe to repeat
log.mark_held(name, batch)

# same task, once a minute; never sends
log.replace_held(name, await destination.inventory())
```

A test replays a failure by calling `await follower.turn(now)` with a fake destination and a made-up time.

## Shape

**A scan is its text** (`record.py`). The id is the hash of the exact text. Flags, match and split values are worked out by `interpret` when needed and never stored, so changing the checksum or the season's fields needs no migration. `FIELDS` is one table that sets the order, names and number columns.

**Two tables hold everything** (`log.py`). `scans` is append-only. `held` lists what each destination has, including records this laptop never scanned. Unsent means "not in `held`". A new record, a lost reply, a row deleted from the Sheet and a replacement laptop are then all the same case, with no separate recovery path.

**Followers share nothing** (`follower.py`). Each is the only writer of its rows in `held`, and the only layer that retries. It runs its own compare between sends, so a compare can never undo a mark from a send in flight. `turn` never raises, so a bug, bad credential or full disk in one sender cannot stop the scanner or the other sender.

**Safe repetition belongs to the destination** (`destinations.py`). Sheets reads its hash column before every append. Litestar ignores ids it already has. The rest of the program does not know the difference.

**"Saved" needs proof.** `scan_line` takes a `Stored`, which only `append` builds, after the commit returns.

Depth: a caller learns `append`, `turn` and two methods per destination. Behind them are dedupe, disk settings, ordering, batching, retry, isolation of refused records, and crash recovery. To follow a scan to both destinations, read `log.py`, `follower.py` and `destinations.py`.

It deliberately does not correct scans, look anything up in TBA, copy one destination to the other, or upgrade old database files.

## Synthesis decision

Four candidates were written separately, each with its own direction. An independent judge and the synthesiser picked the same base and found the same main defect in it.

**Base: "log and followers".** It had the smallest public surface and the shortest path from scan to destination. Three defects had to be fixed:

- A replacement laptop that rescanned a QR already in the Sheet added a second row. Its "maybe sent" mark knew only about attempts from the same laptop.
- An unexpected error in one sender stopped the scanner too.
- A record refused forever blocked everything behind it.

**Grafted from "separate processes":**

- The single `held` table. It replaced the base's delivery table, its "maybe sent" flag and its side table for remote-only records.
- Reading the hash column before every append.
- Sender failures that stay inside that sender. The behaviour was taken, not the three processes.

**Grafted from "pure core, thin shell":**

- `turn(now)`, so failures replay without a clock or network.
- Halving a refused batch until the bad record is alone.
- Reopening the database after a failed write, the macOS sync setting, and the lock that refuses a second copy of the program.
- Not trusting a 200 reply that has the wrong body.
- Gaps judged per destination.

**From "smallest thing that works":** the field table that drives order and types. The pure core had one too.

**Rejected:**

- *Three processes sharing the file.* Three terminals on a laptop, and a scanner outside Docker with senders inside it would share a WAL database across a virtual machine.
- *The whole program as one `step(state, event)` function.* The strongest for testing, but it needs 33 classes where this design has 18. `turn` keeps most of the benefit.
- *Sent state in memory only.* After an offline restart it cannot say how many scans are waiting.
- *Compare as a separate task from send.* A compare that started before a send could unmark it.
- *`gspread-asyncio`.* It retries forever by default. Everything it adds would have to be switched off, so the design uses plain `gspread` in a thread.

**Checked:** `mypy --strict` passes. A throwaway implementation that followed the TODO comments was replayed against fake destinations: crash between append and mark, lost reply, replacement laptop before and after its first compare, one destination down, a bug in one sender, a full disk, a refused record, a deleted row, and 300 random mixes of these. Every scan reported as saved ended up in the fake Sheet exactly once. No real scanner, Google account, Litestar app, power cut or Windows machine was involved.

## Tradeoffs accepted

- We accept one extra Sheets read per append in exchange for having no "maybe sent" state.
- We accept SQLite calls on the event loop, one disk sync of stall each, in exchange for one connection and no locks.
- We accept working out every slot again for the status line, about 500 texts an event, in exchange for storing nothing derived.
- We accept up to 2 s before a send starts in exchange for no signalling between the reader and the followers.
- We accept that a refused record is tried again after each compare, in exchange for never giving up on it silently.

## Alternatives considered

- **A sent column per destination on the scan row.** Smaller, but the reader and both senders write the same row, and records from another laptop have nowhere to live.
- **An in-memory queue per destination with SQLite behind it.** Faster, but the queue and the file are two versions of the truth, and every crash window needs its own repair.
- **A position counter per follower**, as in a textbook log. One number, but it cannot express "newest first" or "the Sheet lost row 40".

## Open questions and risks

- Can the Litestar app list the ids and texts it holds (`GET /scans`)? The minute compare and the gap list need it. Without it, sending still works.
- What does the scanner send at the end of a code, and does it have a serial mode? With no line ending, no scan ever completes. In keyboard mode, do tabs and accented names survive?
- Which OS runs on the event laptop? Docker Desktop on Windows and macOS does not pass USB serial devices through by default, so the program may have to run outside the compose stack.
- When does the checksum ship? It changes the QR text, so a match scanned before and after the change becomes two records. Between events is safest.
- Will two laptops ever scan at once? Both could append the same QR between each other's reads. A timed-out append that lands more than 5 s late has the same result. Should the formula tabs drop repeated hashes?
- What should practice and playoff matches be called? The QR carries only a number, and the web app labels every match `QM`.

## Next implementation step

Write `interpret` and `ScanLog.append`, with a test that kills the process right after the commit and finds the row.

## Sources

- QR layout and field names: `toQrData` and `COMMENTS` in `web/src/routes/_scouting.tsx`.
- Retry behaviour: `gspread_asyncio/__init__.py` 3.0.0, `ClientManager._call` and `handle_gspread_error`. `gspread/http_client.py` 6.2.1, `HTTPClient` and the opt-in `BackOffHTTPClient`.
- Serial support on Windows, macOS and Linux: `serialx` 1.15.1 package metadata on PyPI.
- Reopening after a failed sync: Rebello et al., "Can Applications Recover from fsync Failures?", USENIX ATC 2020, pp. 761-763.
- Setting WAL and `synchronous` explicitly: Zheng et al., "Torturing Databases for Fun and Profit", OSDI 2014, pp. 459-460. Pillai et al., "All File Systems Are Not Created Equal", OSDI 2014, p. 443.
- Handling every reported error: Yuan et al., "Simple Testing Can Prevent Most Critical Failures", OSDI 2014, p. 250.
- One retry layer: Bronson et al., "Metastable Failures in Distributed Systems", HotOS 2021, pp. 2-4 of the PDF.
