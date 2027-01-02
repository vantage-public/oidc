CREATE TABLE picker (
  id   TEXT PRIMARY KEY,
  name TEXT NOT NULL
);

-- One row per picker's account at the provider. Vantage chooses no ids here, so the database does.
CREATE TABLE auth_method (
  id           TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(16)))),
  person       TEXT NOT NULL REFERENCES picker(id) ON DELETE CASCADE,
  kind         TEXT NOT NULL,      -- the issuer
  subject      TEXT,
  secret       TEXT,
  enabled      BOOLEAN NOT NULL DEFAULT 1,
  expires_at   INTEGER,
  last_used_at INTEGER,
  created_at   INTEGER,
  UNIQUE (kind, subject)           -- one account at the provider is one picker
);

CREATE TABLE label (
  id         TEXT PRIMARY KEY,
  picker_id  TEXT NOT NULL REFERENCES picker(id),
  sku        TEXT NOT NULL,
  bin        TEXT NOT NULL,
  quantity   INTEGER NOT NULL,
  printed_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
