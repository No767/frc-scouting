CREATE TABLE IF NOT EXISTS scans (
    id INTEGER PRIMARY KEY,
    scan_key TEXT NOT NULL UNIQUE,
    scouter_name TEXT,
    event_code TEXT,
    match_number INTEGER,
    position TEXT CHECK (position IN ('R1', 'R2', 'R3', 'B1', 'B2', 'B3')),
    team TEXT,
    auto_coral BLOB NOT NULL CHECK (json_valid(auto_coral, 8)),
    tele_coral BLOB NOT NULL CHECK (json_valid(tele_coral, 8)),
    endgame TEXT,
    notes TEXT,
    synced BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS scan_remarks (
    id INTEGER PRIMARY KEY,
    scan_id INTEGER NOT NULL REFERENCES scans (id) ON DELETE CASCADE,
    remark TEXT
);

CREATE INDEX IF NOT EXISTS scan_remarks_scan_id ON scan_remarks (scan_id);
