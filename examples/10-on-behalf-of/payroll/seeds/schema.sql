CREATE TABLE employee (
  id   TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  iss  TEXT NOT NULL,
  sub  TEXT NOT NULL,
  UNIQUE (iss, sub)
);

CREATE TABLE reimbursement (
  id          TEXT PRIMARY KEY,
  employee_id TEXT NOT NULL REFERENCES employee(id),
  amount      INTEGER NOT NULL,
  note        TEXT NOT NULL,
  filed_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE audit (
  id          TEXT PRIMARY KEY,
  action      TEXT NOT NULL,
  target      TEXT NOT NULL,
  employee_id TEXT,
  act         TEXT NOT NULL,
  at          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
