-- `sub` is the id each person has in provider/idp/seeds/seed.sql (and in Keycloak's realm).
-- Noor is a contractor: not on the payroll.
INSERT INTO employee (id, name, iss, sub) VALUES
  ('e-118', 'Maya Lind',   'http://127.0.0.1:8191', '6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d1a01'),
  ('e-204', 'Omar Haddad', 'http://127.0.0.1:8191', '6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d1a02');
