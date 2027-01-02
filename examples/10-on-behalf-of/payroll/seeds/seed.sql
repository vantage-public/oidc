-- `iss` is the provider, idp/ on 8210, and `sub` each person's row id there
-- (idp/seeds/person.yaml). Noor is a contractor: not on the payroll.
INSERT INTO employee (id, name, iss, sub) VALUES
  ('e-118', 'Maya Lind',   'http://127.0.0.1:8210', 'maya'),
  ('e-204', 'Omar Haddad', 'http://127.0.0.1:8210', 'omar');
