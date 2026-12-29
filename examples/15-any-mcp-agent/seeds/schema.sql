-- The on-call rota, and the incidents open now.
CREATE TABLE engineer (
  id   TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  iss  TEXT NOT NULL,
  sub  TEXT NOT NULL,
  UNIQUE (iss, sub)
);

CREATE TABLE incident (
  id              TEXT PRIMARY KEY,
  title           TEXT NOT NULL,
  service         TEXT NOT NULL,
  opened_at       TEXT NOT NULL,
  acknowledged_by TEXT
);
