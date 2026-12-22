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
  roles        TEXT NOT NULL DEFAULT '[]',
  created_at   TIMESTAMP,
  last_seen_at TIMESTAMP
);

CREATE TABLE coffee (
  id         TEXT PRIMARY KEY,
  name       TEXT NOT NULL,
  origin     TEXT NOT NULL,
  bags       INTEGER NOT NULL CHECK (bags >= 0),
  cost_price DECIMAL NOT NULL        -- euros per kilo
);
