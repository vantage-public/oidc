CREATE TABLE member (
  id   TEXT PRIMARY KEY,
  name TEXT NOT NULL
);

-- One row per account at the provider. Vantage chooses no ids here, so the database does.
CREATE TABLE auth_method (
  id           TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(16)))),
  person       TEXT NOT NULL REFERENCES member(id) ON DELETE CASCADE,
  kind         TEXT NOT NULL,
  subject      TEXT,
  secret       TEXT,
  enabled      BOOLEAN NOT NULL DEFAULT 1,
  expires_at   INTEGER,
  last_used_at INTEGER,
  created_at   INTEGER,
  UNIQUE (kind, subject)             -- one account at the provider is one member
);

CREATE TABLE loan (
  id        TEXT PRIMARY KEY,
  member_id TEXT NOT NULL REFERENCES member(id),
  title     TEXT NOT NULL,
  author    TEXT NOT NULL,
  due_on    TEXT NOT NULL,
  reserved  BOOLEAN NOT NULL DEFAULT FALSE
);
