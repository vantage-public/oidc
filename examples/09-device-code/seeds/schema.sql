CREATE TABLE picker (
  id   TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  iss  TEXT NOT NULL,
  sub  TEXT NOT NULL,
  UNIQUE (iss, sub)
);

CREATE TABLE label (
  id         TEXT PRIMARY KEY,
  picker_id  TEXT NOT NULL REFERENCES picker(id),
  sku        TEXT NOT NULL,
  bin        TEXT NOT NULL,
  quantity   INTEGER NOT NULL,
  printed_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
