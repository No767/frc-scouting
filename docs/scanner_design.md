# Scanner design

The scouting laptop writes every scan to SQLite before the scan goes anywhere else. Saving works with no internet. Google Sheets receives each scan when a connection is available, and a scan that is already in the sheet is skipped.

Each scan reaches the laptop as one line of JSON from a QR scanner. The program rejects any line that is not a complete match record. This document covers what happens to a record from that point on.

## The outbox

SQLite is an outbox: a queue on disk that keeps its history. Saving and sending share the database file and nothing else.

```mermaid
flowchart LR
    record["Match record"] --> key["Compute the scan key"]

    subgraph laptop["Scouting laptop"]
        key --> commit["Commit the scan"] --> db[("scans.db")]
        db -->|"synced = FALSE"| sender["Sender"]
        sender -->|"set synced = TRUE"| db
    end

    sender <-->|HTTPS| sheet["Google Sheets"]
```

Three rules govern the outbox:

1. A scan is committed before anything else uses it.
2. Every scan stays in the database after it is sent. Sending changes one column and deletes nothing.
3. `scans.db` is disposable. The phones and the sheet hold the other copies.

A match gains one more copy at each step:

| Step                            | Phone | Laptop | Sheet |
| ------------------------------- | ----- | ------ | ----- |
| The scouter saves the match     | Yes   |        |       |
| The laptop commits the scan     | Yes   | Yes    |       |
| The sender marks it as `synced` | Yes   | Yes    | Yes   |

The phone holds the only other copy of a scan that has not reached the sheet.

## The scan key

Every scan is identified by its content. The program builds the key in three steps:

1. It reads the scanned line of JSON into a `ScoutingForm`, which holds every field of the match: scouter, event, match number, position, team, coral counts, endgame, comments, and notes.
2. It writes the `ScoutingForm` back out as JSON. The fields always come out in the same order with no extra spaces, whatever the scanned line looked like.
3. It hashes that JSON with BLAKE3. The hash is the scan key, 64 characters long:

```text
f4f56e83d2cbabf1d567f1e761821f841077c6d23af10f56775b17aa71830d33
```

The same record produces the same key on every laptop and in every database. A record with one changed value produces a different key. This allows for verification of said data and to give a unique identity for each scan to avoid duplicates.

The key is stored in two places: the `scan_key` column in SQLite and the `Scan Key` column in the sheet. The SQLite `id` has no meaning outside the laptop. It starts again at 1 in every new database.


## What a scan looks like on disk

A scan is stored as separate fields across two tables. `scanner/src/schema.sql` defines both, and Atlas creates them before the program starts. The current schema is for the 2025 game. `auto_coral` and `tele_coral` count the coral scored on each level during the autonomous and teleoperated periods respectively.

Qualification match 14, position Red 2, is one row in `scans`:

| Column         | Value                           |
| -------------- | ------------------------------- |
| `id`           | `1`                             |
| `scan_key`     | `f4f56e83…`                     |
| `scouter_name` | `Sam`                           |
| `event_code`   | `2026cacac`                     |
| `match_number` | `14`                            |
| `position`     | `R2`                            |
| `team`         | `5507`                          |
| `auto_coral`   | `{"L4":2,"L3":0,"L2":0,"L1":1}` |
| `tele_coral`   | `{"L4":5,"L3":3,"L2":0,"L1":0}` |
| `endgame`      | `deep_success`                  |
| `notes`        | `Tipped once, recovered`        |
| `synced`       | `FALSE`                         |

Each comment is one row in `scan_remarks`, linked to the scan by `scan_id`:

| `id` | `scan_id` | `remark`         |
| ---- | --------- | ---------------- |
| `1`  | `1`       | `Fast Drive`     |
| `2`  | `1`       | `Played Defense` |

The database enforces the structure:

- `scan_key` is unique.
- `position` is one of `R1`, `R2`, `R3`, `B1`, `B2`, or `B3`.
- `auto_coral` and `tele_coral` are valid JSONB.
- Every remark belongs to a scan. Deleting a scan deletes its remarks.
- `synced` is never null, and every new scan starts as `FALSE`.

## Saving a scan

One scan is one transaction. The scan and all of its remarks commit together or not at all:

```sql
BEGIN;

INSERT INTO scans (scan_key, scouter_name, ...)
VALUES (?, ?, ...)
ON CONFLICT (scan_key) DO NOTHING
RETURNING id;

INSERT INTO scan_remarks (scan_id, remark) VALUES (?, ?);

COMMIT;
```

`RETURNING id` decides what happens next. A new scan returns its `id`, and the remarks are written under it. A scan that is already saved returns nothing, and no remarks are written. Scanning the same code any number of times leaves one scan and one set of remarks.

A corrected match has a new key and becomes a new row. The original row stays.

### One connection per operation

Each operation opens a connection, does its work, and closes the connection. The program holds no long-lived connection, and saving and sending never share one. A rollback on one connection cannot undo work on another.

Closing a connection also ends its transaction. If an error or a shutdown interrupts a save before the commit, SQLite discards the unfinished transaction.

Every connection uses the same settings:

| Setting        | Value   | Effect                                                    |
| -------------- | ------- | --------------------------------------------------------- |
| `journal_mode` | `WAL`   | Reads and writes run at the same time                     |
| `synchronous`  | `EXTRA` | A commit is flushed to disk before it returns             |
| `busy_timeout` | `5000`  | A blocked write waits up to 5 seconds for the other write |
| `foreign_keys` | `ON`    | Remarks cannot exist without a scan                       |

If a write waits longer than 5 seconds, the program rolls back the save and names the match to scan again:

```text
ERROR    The database is locked, scan match 14 again
```

## From SQLite to the sheet

Each commit wakes the sender, `ScanDispatcher`. The wake-up only says that a scan was saved. The sender takes its work from SQLite:

1. The sender selects every scan where `synced` is `FALSE`.
2. It reads the tab and collects the keys already in it.
3. It appends the scans whose keys are missing, in one request.
4. It sets `synced` to `TRUE` for every selected scan, in one transaction.

Marking comes last. No transaction is open while the request to Google is in progress, so a slow connection never blocks a save.

The sender also makes one pass at startup. Between passes it waits for the next scan, with no timer. After an outage, the next scan of any code sends the whole backlog, including a code that is already saved.

Row 1 of the tab holds the headers, and the sender places each value by header name. The columns can be in any order. The keys go in the column named `Scan Key`, and without that column the sender cannot recognize a scan that is already in the sheet.

## What survives a failure

| Failure                                      | State afterward                              | Recovery                                         |
| -------------------------------------------- | -------------------------------------------- | ------------------------------------------------ |
| The program stops before the commit          | Nothing is saved                             | Scanning the code again saves it                 |
| The program stops after the commit           | The scan is saved with `synced` as `FALSE`   | The first pass after a restart sends it          |
| The internet is down                         | Every scan is saved with `synced` as `FALSE` | The next scan after the outage sends all of them |
| Google adds the rows, but the reply is lost  | The scans are in the sheet, still `FALSE`    | The next pass finds the keys and appends nothing |
| The program stops after the append           | The scans are in the sheet, still `FALSE`    | The first pass after a restart marks them        |
| The database stays locked for over 5 seconds | That scan is not saved                       | Scanning the named match again saves it          |
| The laptop is lost                           | The sheet has every scan that was sent       | The phones still hold the rest                   |

### A replacement laptop

A replacement laptop starts with an empty database and needs nothing from the old one. Matches that never reached the sheet are still on the **Saved** page of each phone. A rescanned match gets the same key it had on the old laptop, so the sender skips it if it is already in the sheet.

## Where the guarantee ends

A committed scan stays on the laptop through a lost connection, a crash, and a restart. Four cases fall outside the guarantee that it also reaches the sheet once:

- **Google rejects the append.** The program does not check the status of the append response. The scans are marked as `synced` without reaching the sheet, and the log reports `Sent`.
- **A request stalls, or Google returns something other than JSON.** The sender stops without a message, and saving continues. The backlog stays on the laptop until the program restarts.
- **An append arrives late.** If Google adds the rows after the next pass has read the tab, the sheet holds the same key twice.
- **A row is deleted from the sheet.** The scan is still marked as `synced` on the laptop. Scanning the code again does not bring the row back.

A gap in the sheet is the only sign of a rejected append.
