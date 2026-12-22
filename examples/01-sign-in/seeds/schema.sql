CREATE TABLE person (
  id    TEXT PRIMARY KEY,
  name  TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE,      -- lowercase
  role  TEXT NOT NULL DEFAULT 'member',
  iss   TEXT,
  sub   TEXT,
  UNIQUE (iss, sub)                -- one account at the provider is one person
);

CREATE TABLE invite (
  id        TEXT PRIMARY KEY,
  email     TEXT NOT NULL UNIQUE,  -- lowercase
  person_id TEXT NOT NULL REFERENCES person(id)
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
