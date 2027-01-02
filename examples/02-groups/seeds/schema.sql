CREATE TABLE person (
  id   TEXT PRIMARY KEY,
  name TEXT NOT NULL
);

-- One row per account at the provider. Vantage chooses no ids here, so the database does.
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
  UNIQUE (kind, subject)             -- one account at the provider is one person
);

CREATE TABLE session (
  id           TEXT PRIMARY KEY,   -- the hash of the cookie, never the cookie
  person_id    TEXT NOT NULL REFERENCES person(id) ON DELETE CASCADE,
  crews        TEXT NOT NULL DEFAULT '[]',
  created_at   TIMESTAMP,
  last_seen_at TIMESTAMP
);

CREATE TABLE crew (
  id   TEXT PRIMARY KEY,             -- the group's path at the provider
  name TEXT NOT NULL
);

CREATE TABLE shift (
  id      TEXT PRIMARY KEY,
  crew_id TEXT NOT NULL REFERENCES crew(id),
  starts  TEXT NOT NULL,             -- the theatre's own time, YYYY-MM-DDTHH:MM
  show    TEXT NOT NULL,
  work    TEXT NOT NULL
);
