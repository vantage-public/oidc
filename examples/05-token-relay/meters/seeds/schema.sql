CREATE TABLE customer (
  id   TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  iss  TEXT NOT NULL,
  sub  TEXT NOT NULL,
  UNIQUE (iss, sub)
);

CREATE TABLE meter (
  id          TEXT PRIMARY KEY,
  customer_id TEXT NOT NULL REFERENCES customer(id),
  kind        TEXT NOT NULL,
  address     TEXT NOT NULL,
  reading     INTEGER NOT NULL,
  unit        TEXT NOT NULL,
  read_on     TEXT NOT NULL
);
