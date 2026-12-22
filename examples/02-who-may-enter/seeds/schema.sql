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
