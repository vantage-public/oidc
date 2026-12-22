CREATE TABLE member (
  id   TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  iss  TEXT NOT NULL,
  sub  TEXT NOT NULL,
  UNIQUE (iss, sub)
);

CREATE TABLE loan (
  id        TEXT PRIMARY KEY,
  member_id TEXT NOT NULL REFERENCES member(id),
  title     TEXT NOT NULL,
  author    TEXT NOT NULL,
  due_on    TEXT NOT NULL,
  reserved  BOOLEAN NOT NULL DEFAULT FALSE
);
