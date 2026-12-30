-- `sub` is the id each person has in provider/realm/vantage-oidc.json; seed.sh changes `iss`
-- and `sub` for the provider PROVIDER names. Noor works in the office, not on the floor.
INSERT INTO picker (id, name, iss, sub) VALUES
  ('p-21', 'Maya Lind',   'http://localhost:8180/realms/vantage-oidc', '6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d1a01'),
  ('p-07', 'Omar Haddad', 'http://localhost:8180/realms/vantage-oidc', '6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d1a02');
