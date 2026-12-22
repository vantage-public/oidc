CREATE TABLE person (
  id   TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  iss  TEXT NOT NULL,
  sub  TEXT NOT NULL,
  UNIQUE (iss, sub)                  -- one account at the provider is one person
);

CREATE TABLE session (
  id           TEXT PRIMARY KEY,   -- the hash of the cookie, never the cookie
  person_id    TEXT NOT NULL REFERENCES person(id) ON DELETE CASCADE,
  username     TEXT NOT NULL,
  created_at   TIMESTAMP,
  last_seen_at TIMESTAMP,
  id_token     TEXT,
  iss          TEXT,
  sub          TEXT,
  sid          TEXT
);
CREATE INDEX session_at_provider ON session (iss, sid);

CREATE TABLE visit (
  id      TEXT PRIMARY KEY,
  doctor  TEXT NOT NULL,
  starts  TIMESTAMP NOT NULL,
  room    TEXT NOT NULL,
  patient TEXT NOT NULL
);
