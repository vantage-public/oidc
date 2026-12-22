CREATE TABLE person (
  id   TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  iss  TEXT NOT NULL,
  sub  TEXT NOT NULL,
  UNIQUE (iss, sub)
);

CREATE TABLE session (
  id               TEXT PRIMARY KEY,   -- the hash of the cookie, never the cookie
  person_id        TEXT NOT NULL REFERENCES person(id) ON DELETE CASCADE,
  created_at       TIMESTAMP,
  last_seen_at     TIMESTAMP,
  access_token     TEXT,
  refresh_token    TEXT,
  token_expires_at TIMESTAMP,
  refreshing_until TIMESTAMP
);
