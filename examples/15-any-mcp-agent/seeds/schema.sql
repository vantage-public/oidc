-- The on-call rota, how each engineer signs in, and the incidents open now.
CREATE TABLE engineer (
  id   TEXT PRIMARY KEY,
  name TEXT NOT NULL
);

-- One row per account at the provider. Vantage chooses no ids here, so the database does.
CREATE TABLE auth_method (
  id           TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(16)))),
  person       TEXT NOT NULL REFERENCES engineer(id) ON DELETE CASCADE,
  kind         TEXT NOT NULL,
  subject      TEXT,
  secret       TEXT,
  enabled      BOOLEAN NOT NULL DEFAULT 1,
  expires_at   INTEGER,
  last_used_at INTEGER,
  created_at   INTEGER,
  UNIQUE (kind, subject)             -- one account at the provider is one engineer
);

CREATE TABLE incident (
  id              TEXT PRIMARY KEY,
  title           TEXT NOT NULL,
  service         TEXT NOT NULL,
  opened_at       TEXT NOT NULL,
  acknowledged_by TEXT
);
