CREATE TABLE person (
  id    TEXT PRIMARY KEY,
  name  TEXT NOT NULL,
  email TEXT,                      -- to show, not to recognise anyone by
  iss   TEXT NOT NULL,
  sub   TEXT NOT NULL,
  UNIQUE (iss, sub)                -- one account at one provider is one person
);

CREATE TABLE session (
  id           TEXT PRIMARY KEY,   -- the hash of the cookie, never the cookie
  person_id    TEXT NOT NULL REFERENCES person(id) ON DELETE CASCADE,
  branch       TEXT,
  provider     TEXT,
  created_at   TIMESTAMP,
  last_seen_at TIMESTAMP
);

CREATE TABLE equipment (
  id       TEXT PRIMARY KEY,
  branch   TEXT NOT NULL,          -- a name from `oidc_providers:`
  name     TEXT NOT NULL,
  taken_by TEXT                    -- empty: in the cupboard
);
