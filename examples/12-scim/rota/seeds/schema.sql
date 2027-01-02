-- Vantage chooses no ids for people and methods here, so the database does.
CREATE TABLE person (
  id   TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(16)))),
  name TEXT NOT NULL
);

CREATE TABLE auth_method (
  id           TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(16)))),
  person       TEXT NOT NULL REFERENCES person(id) ON DELETE CASCADE,
  kind         TEXT NOT NULL,
  subject      TEXT,
  secret       TEXT,
  enabled      BOOLEAN NOT NULL DEFAULT 1,
  expires_at   INTEGER,
  last_used_at INTEGER,
  created_at   INTEGER,
  email        TEXT,
  UNIQUE (kind, subject)             -- one account at the provider is one cook
);

CREATE TABLE session (
  id           TEXT PRIMARY KEY,   -- the hash of the cookie, never the cookie
  person_id    TEXT NOT NULL REFERENCES person(id) ON DELETE CASCADE,
  name         TEXT NOT NULL,
  created_at   TIMESTAMP,
  last_seen_at TIMESTAMP,
  id_token     TEXT,
  iss          TEXT,
  sub          TEXT,
  sid          TEXT
);
CREATE INDEX session_at_provider ON session (iss, sid);

CREATE TABLE shift (
  id      TEXT PRIMARY KEY,
  day     TEXT NOT NULL,
  starts  TEXT NOT NULL,
  station TEXT NOT NULL,
  cook    TEXT NOT NULL
);
