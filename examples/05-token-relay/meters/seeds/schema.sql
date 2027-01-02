CREATE TABLE customer (
  id   TEXT PRIMARY KEY,
  name TEXT NOT NULL
);

-- One row per account at the provider. Vantage chooses no ids here, so the database does.
CREATE TABLE auth_method (
  id           TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(16)))),
  person       TEXT NOT NULL REFERENCES customer(id) ON DELETE CASCADE,
  kind         TEXT NOT NULL,
  subject      TEXT,
  secret       TEXT,
  enabled      BOOLEAN NOT NULL DEFAULT 1,
  expires_at   INTEGER,
  last_used_at INTEGER,
  created_at   INTEGER,
  UNIQUE (kind, subject)             -- one account at the provider is one customer
);

CREATE TABLE meter (
  id          TEXT PRIMARY KEY,
  customer_id TEXT NOT NULL REFERENCES customer(id),
  kind        TEXT NOT NULL,
  address     TEXT NOT NULL,
  reading     INTEGER NOT NULL,
  unit        TEXT NOT NULL,
  read_on     TEXT NOT NULL
);
