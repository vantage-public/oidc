CREATE TABLE person (
  id    TEXT PRIMARY KEY,
  name  TEXT NOT NULL,
  email TEXT                       -- to show, not to recognise anyone by
);

-- One row per account at a branch's provider. Vantage chooses no ids here, so the database does.
CREATE TABLE auth_method (
  id           TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(16)))),
  person       TEXT NOT NULL REFERENCES person(id) ON DELETE CASCADE,
  kind         TEXT NOT NULL,      -- emea or america
  subject      TEXT,
  secret       TEXT,
  enabled      BOOLEAN NOT NULL DEFAULT 1,
  expires_at   INTEGER,
  last_used_at INTEGER,
  created_at   INTEGER,
  UNIQUE (kind, subject)           -- one account at one provider is one person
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
