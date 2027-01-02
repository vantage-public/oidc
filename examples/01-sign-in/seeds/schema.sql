CREATE TABLE person (
  id    TEXT PRIMARY KEY,
  name  TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE,      -- lowercase
  role  TEXT NOT NULL DEFAULT 'member'
);

-- One row per way a person signs in. Vantage chooses no ids here, so the database does.
CREATE TABLE auth_method (
  id           TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(16)))),
  person       TEXT NOT NULL REFERENCES person(id) ON DELETE CASCADE,
  kind         TEXT NOT NULL,
  subject      TEXT,               -- NULL while the invite waits
  secret       TEXT,
  enabled      BOOLEAN NOT NULL DEFAULT 1,
  expires_at   INTEGER,
  last_used_at INTEGER,
  created_at   INTEGER,
  email        TEXT,               -- lowercase
  UNIQUE (kind, subject)           -- one account at the provider is one person
);

CREATE TABLE session (
  id           TEXT PRIMARY KEY,   -- the hash of the cookie, never the cookie
  person_id    TEXT NOT NULL REFERENCES person(id) ON DELETE CASCADE,
  role         TEXT,
  created_at   TIMESTAMP,
  last_seen_at TIMESTAMP
);

CREATE TABLE tool (
  id          TEXT PRIMARY KEY,
  name        TEXT NOT NULL,
  shelf       TEXT NOT NULL,
  borrowed_by TEXT                 -- empty: on its shelf
);
