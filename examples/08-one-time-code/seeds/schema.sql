CREATE TABLE person (
  id   TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  iss  TEXT NOT NULL,
  sub  TEXT NOT NULL,
  UNIQUE (iss, sub)
);

CREATE TABLE session (
  id           TEXT PRIMARY KEY,   -- the hash of the cookie, never the cookie
  person_id    TEXT NOT NULL REFERENCES person(id) ON DELETE CASCADE,
  code_used    BOOLEAN NOT NULL,
  created_at   TIMESTAMP,
  last_seen_at TIMESTAMP,
  id_token     TEXT
);

CREATE TABLE item (                -- what is in the safe
  id   TEXT PRIMARY KEY,
  icon TEXT NOT NULL,
  name TEXT NOT NULL
);
