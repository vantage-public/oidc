CREATE TABLE person (
  id   TEXT PRIMARY KEY,
  name TEXT NOT NULL
);

-- One row per account at the provider. Vantage chooses no ids here, so the database does.
CREATE TABLE auth_method (
  id           TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(16)))),
  person       TEXT NOT NULL REFERENCES person(id) ON DELETE CASCADE,
  kind         TEXT NOT NULL,      -- the issuer
  subject      TEXT,
  secret       TEXT,
  enabled      BOOLEAN NOT NULL DEFAULT 1,
  expires_at   INTEGER,
  last_used_at INTEGER,
  created_at   INTEGER,
  UNIQUE (kind, subject)           -- one account at the provider is one person
);

CREATE TABLE session (
  id           TEXT PRIMARY KEY,   -- the hash of the cookie, never the cookie
  person_id    TEXT NOT NULL REFERENCES person(id) ON DELETE CASCADE,
  roles        TEXT,               -- JSON list
  email        TEXT,               -- sent as login_hint when a step-up signs her in again
  created_at   TIMESTAMP,
  last_seen_at TIMESTAMP
);

CREATE TABLE payout (
  id           TEXT PRIMARY KEY,
  payee        TEXT NOT NULL,
  amount       INTEGER NOT NULL,   -- whole euros
  approved_by  TEXT REFERENCES person(id),
  approved_at  TIMESTAMP,
  approved_acr TEXT
);
