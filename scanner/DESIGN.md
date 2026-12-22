# Scanner design

The scanner program runs on the scouting laptop. It reads match QR codes from a
wired USB scanner, saves each scan to SQLite, and sends each scan to Google
Sheets and to the Litestar app. Scanning continues when the internet is down.

Status: proposed. The program is not built.

## Pipeline

```mermaid
flowchart LR
    phone["Scouter's phone<br/>shows the QR code"]
    usb["USB scanner"]

    subgraph laptop["Scouting laptop"]
        program["Scanner program"]
        db[("SQLite")]
    end

    sheets["Google Sheets"]
    litestar["Litestar app"]
    pg[("Postgres")]
    dash["Dashboard"]

    phone --> usb --> program
    program <--> db
    program --> sheets
    program --> litestar --> pg --> dash
```

| Part            | Responsibility                                                                  |
| --------------- | ------------------------------------------------------------------------------- |
| Phone           | Collects match data, shows the QR code, and keeps saved matches                 |
| USB scanner     | Reads the QR code and passes the text to the laptop                             |
| Scanner program | Saves every scan, tells the operator the result, and sends to both destinations |
| SQLite          | Holds scans on the laptop until both destinations have them                     |
| Google Sheets   | Holds every scan in a protected raw tab. Other tabs read from it with formulas  |
| Litestar app    | Writes scans to Postgres and serves the dashboard                               |

Google Sheets and the Litestar app are the two destinations. Each one receives
every scan directly from the scanner program.

## Rules

1. Save a scan to SQLite before showing `Saved`.
2. Run each SQLite transaction as one `async_run()` call. Never leave a
   transaction open across an `await`.
3. Never edit, correct, or reject a scan. Flag a problem, then save and send the
   scan as usual.
4. Give each destination its own sender. A sender that fails never stops
   scanning or the other sender.
5. Retry only in the sender. Turn off retries in every client library.
6. Never copy data from one destination to the other.
7. Treat the SQLite file as disposable. Do not back it up or restore it.
8. Run one scouting laptop at a time.
9. Keep matches on the phones until Google Sheets or Postgres has them.

## One scan, start to finish

```mermaid
sequenceDiagram
    actor Operator
    participant Program as Scanner program
    participant DB as SQLite
    participant Sheets as Google Sheets
    participant Litestar as Litestar app

    Operator->>Program: Scan the QR code for QM14, Red 2
    Program->>DB: Save the scan
    DB-->>Program: Committed
    Program-->>Operator: Saved: QM14, Red 2
    par Sheets sender
        Program->>Sheets: Read the ID column
        Program->>Sheets: Append the missing rows
        Sheets-->>Program: Done
        Program->>DB: Record that Sheets has the scan
    and Litestar sender
        Program->>Litestar: POST the scan
        Litestar-->>Program: Saved to Postgres
        Program->>DB: Record that Litestar has the scan
    end
```

The operator sees one of these messages after every scan:

| Message                   | Meaning                                                  | Operator action                      |
| ------------------------- | -------------------------------------------------------- | ------------------------------------ |
| `Saved: QM14, Red 2`      | The scan is on the laptop's disk                         | Scan the next phone                  |
| `Saved: match unreadable` | The scan is saved, but its match or position is unusable | Show the QR code again and rescan it |
| `Already saved`           | The same QR code was scanned before                      | Scan the next phone                  |
| `NOT SAVED, scan again`   | The save failed                                          | Scan the same phone again            |

If no message appears, the program did not receive the scan. Scan it again.

## Data

### QR text

The QR text is 34 tab-separated fields. `toQrData` in
[`web/src/routes/_scouting.tsx`](../web/src/routes/_scouting.tsx) builds it.

| Fields | Content                                      | Type           |
| ------ | -------------------------------------------- | -------------- |
| 1      | Event code, such as `2026cacac`              | Text           |
| 2      | Match number                                 | Number         |
| 3      | Position, `R1` to `R3` or `B1` to `B3`       | Text           |
| 4      | Team number, which can be empty              | Number         |
| 5      | Scouter name                                 | Text           |
| 6-9    | Autonomous coral, L1 to L4                   | Number         |
| 10-13  | Teleop coral, L1 to L4                       | Number         |
| 14     | Endgame                                      | Text           |
| 15-33  | The 19 comments, in the order of `COMMENTS`  | Number, 0 or 1 |
| 34     | Notes                                        | Text           |
| 35     | Checksum. The web app does not send this yet | 8 hex digits   |

The checksum is the CRC32 of fields 1 to 34, tabs included. The program accepts a
QR code without a checksum and does not flag it.

### Scan

| Value | Definition                                                |
| ----- | --------------------------------------------------------- |
| ID    | SHA-256 of the exact scanned text                         |
| Text  | The exact scanned text, without the scanner's line ending |
| Flags | Zero or more of the flags below                           |

| Flag                | Set when                                              |
| ------------------- | ----------------------------------------------------- |
| `bad checksum`      | The checksum does not match the text                  |
| `wrong field count` | The text does not have 34 fields, or 35 with checksum |
| `unreadable field`  | A number or the position cannot be read               |

### SQLite

| Table   | Columns                     | Content                                      |
| ------- | --------------------------- | -------------------------------------------- |
| `scans` | `seq`, `id`, `text`         | Every scan made on this laptop               |
| `held`  | `destination`, `id`, `text` | Every scan each destination is known to have |

`id` is unique in `scans`. `destination` and `id` together are unique in `held`. A
scan is unsent when `held` has no row for it and that destination.

The program opens one connection with `apsw.Connection.as_async()`, and every task
shares it. Set `journal_mode=WAL`, `synchronous=FULL`, and
`locking_mode=EXCLUSIVE` when it opens. On macOS, also set `fullfsync=ON`.

The tasks also share the connection's transactions. If a sender leaves a
transaction open and then rolls it back, a scan saved in between is lost. Rule 2
prevents this.

Close the connection in every exit path, including errors. An open connection
keeps the program from exiting.

### Google Sheets raw tab

| Column        | Content                                 |
| ------------- | --------------------------------------- |
| A             | ID                                      |
| B             | Scanned text                            |
| C             | Flags, separated by semicolons          |
| D and onwards | Fields 1 to 34, with numbers as numbers |

Append rows with `valueInputOption=RAW`. If a scan has the wrong field count,
leave column D and onwards empty.

### Litestar endpoints

These endpoints are proposed. They must be agreed with the Litestar app.

| Request       | Body                                  | Response                                      |
| ------------- | ------------------------------------- | --------------------------------------------- |
| `POST /scans` | A list of ID, text, flags, and fields | The IDs that are saved, sent after the commit |
| `GET /scans`  | None                                  | The ID and text of every scan in Postgres     |

`POST /scans` ignores an ID that Postgres already has and reports it as saved.

## Sending

Each sender repeats this loop:

```mermaid
flowchart TB
    start(["Start"]) --> due{"60 s since<br/>the last compare?"}
    due -->|yes| compare["Read every ID the destination has<br/>and replace its rows in held"]
    due -->|no| pick
    compare --> pick["Pick up to 50 unsent scans,<br/>newest first"]
    pick --> any{"Any unsent?"}
    any -->|no| wait["Wait 2 s"]
    any -->|yes| send["Send the batch"]
    send -->|saved| mark["Add the scans to held"] --> wait
    send -->|failed or timed out| backoff["Wait 5 s, then double<br/>up to 60 s"]
    wait --> due
    backoff --> due
```

The compare never sends. A scan that a destination has lost becomes unsent, and
the next batch sends it again.

| Setting               | Value                         |
| --------------------- | ----------------------------- |
| Batch interval        | 2 seconds                     |
| Batch size            | 50 scans                      |
| First retry           | 5 seconds                     |
| Longest retry         | 60 seconds                    |
| Compare interval      | 60 seconds, and once at start |
| Google Sheets timeout | 15 seconds                    |
| Litestar timeout      | 10 seconds                    |

The Sheets sender reads the ID column before every append and leaves out rows
that are already there. The Litestar sender posts without checking.

If a destination refuses a batch because of its content, the sender halves the
batch until the refused scan is alone. It skips that scan, sends the rest, and
tries the refused scan again after the next compare.

## Failures

| Failure                        | Program behavior                                        | Operator action                                                     |
| ------------------------------ | ------------------------------------------------------- | ------------------------------------------------------------------- |
| Internet is down               | Keeps saving scans and sends them when it returns       | Keep scanning                                                       |
| One destination is down        | Keeps sending to the other destination                  | Keep scanning                                                       |
| Google or Litestar login fails | Shows the problem and keeps saving scans                | Fix the setting, then restart the program                           |
| Scanner is unplugged           | In serial mode, reopens it every second                 | Plug it in and repeat the last scan                                 |
| Program stops                  | Sends the unsent scans after a restart                  | Restart it and repeat the last scan                                 |
| Disk is full                   | Shows `NOT SAVED, scan again`                           | Free some space and repeat the scan                                 |
| Laptop dies                    | Starts empty on the replacement and lists missing scans | Start the program on a spare laptop, then rescan the listed matches |

### Internet outage

```mermaid
sequenceDiagram
    actor Operator
    participant Program as Scanner program
    participant DB as SQLite
    participant Dest as Destination

    Note over Program,Dest: Internet goes down
    Operator->>Program: Scan QM15, all six positions
    Program->>DB: Save six scans
    Program-->>Operator: Saved, six times
    Program-xDest: Send fails
    Note over Program,Dest: Internet returns
    Operator->>Program: Scan QM16, all six positions
    Program->>DB: Save six scans
    Program->>Dest: Send QM16 and QM15, newest first
    Dest-->>Program: Saved
```

### Replacement laptop

```mermaid
sequenceDiagram
    actor Operator
    participant New as Replacement laptop
    participant Dest as Google Sheets and Litestar

    Note over New: SQLite is empty
    Operator->>New: Start the program
    New->>Dest: Read every scan each destination has
    Dest-->>New: QM1 to QM20, without QM19 Blue 1
    New-->>Operator: Rescan from phones: QM19, Blue 1
    Operator->>New: Scan QM19, Blue 1 from the phone's Saved page
    New-->>Operator: Saved: QM19, Blue 1
    New->>Dest: Send QM19, Blue 1
```

The missing list covers matches 1 to the highest match seen. A later match that
never reached a destination is not on the list, so check the last few matches
against the phones.

While the laptop is offline, unsent scans exist only on the laptop and the
phones.

## Running the program

The program is a Python script in `scanner/`. It is run directly and is not built
or installed as a package. It must run on a laptop without Docker, and in the
Docker Compose stack.

| Purpose             | Tool                |
| ------------------- | ------------------- |
| Python and packages | uv                  |
| Command line        | `cyclopts`          |
| Concurrency         | asyncio             |
| HTTP                | `aiohttp[speedups]` |
| SQLite              | `apsw`              |
| Type checks         | ty                  |

Pass each setting as an option or as an environment variable. If both are set, the
option is used.

| Setting                 | Option                 | Environment variable      | Default                 |
| ----------------------- | ---------------------- | ------------------------- | ----------------------- |
| SQLite file             | `--db`                 | `SCAN_DB`                 | `scans.db`              |
| Serial port             | `--port`               | `SCAN_PORT`               | None, for keyboard mode |
| Spreadsheet ID          | `--sheet-id`           | `SCAN_SHEET_ID`           | None                    |
| Raw tab name            | `--sheet-tab`          | `SCAN_SHEET_TAB`          | `raw`                   |
| Google credentials file | `--google-credentials` | `SCAN_GOOGLE_CREDENTIALS` | None                    |
| Litestar URL            | `--litestar-url`       | `SCAN_LITESTAR_URL`       | None                    |
| Litestar token          | None                   | `SCAN_LITESTAR_TOKEN`     | None                    |

The Litestar token has no option because other users of the laptop can see the
options of a running program.

If the settings for one destination are missing, the program shows which setting
is missing and runs without that destination.

## Checks before an event

Run every check on the event laptop with the event scanner.

| Check                                            | Expected result                                                        |
| ------------------------------------------------ | ---------------------------------------------------------------------- |
| Scan one QR code twice                           | `Saved`, then `Already saved`. One row in each destination             |
| Turn off Wi-Fi, scan six codes, turn on Wi-Fi    | Six `Saved` messages. Six rows in each destination after it reconnects |
| Stop the Litestar app and scan one code          | Google Sheets gets the row. Litestar gets it after a restart           |
| Kill the program just after a scan, then restart | One row in each destination                                            |
| Unplug the scanner, plug it in, and scan         | `Saved`, without a restart                                             |
| Delete one row from a copy of the raw tab        | The row returns within about a minute                                  |
| Start with an empty SQLite file                  | The missing list matches the gaps in the destinations                  |
| Scan a match with 500 characters of notes        | The scanned text matches the phone exactly                             |

## Open decisions

| Decision                                      | Affects                                                   |
| --------------------------------------------- | --------------------------------------------------------- |
| Scanner in serial mode or keyboard mode       | How the program reads scans, and which window needs focus |
| Line ending the scanner sends after each code | Where one scan ends and the next begins                   |
| Operating system of the event laptop          | Whether the scanner can be used from inside Docker        |
| Litestar endpoints                            | The compare and the missing list need `GET /scans`        |
| When the web app starts sending the checksum  | A match scanned before and after the change gets two IDs  |

## Not included

- Correcting scans against The Blue Alliance
- Dashboard and Postgres table design
- Sending from phones
- Syncing between two scouting laptops
