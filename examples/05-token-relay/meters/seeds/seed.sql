-- `sub` is the id each person has in provider/realm/vantage-oidc.json. Noor isn't a customer.
INSERT INTO customer (id, name, iss, sub) VALUES
  ('c-1041', 'Maya Lind',   'http://localhost:8180/realms/vantage-oidc', '6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d1a01'),
  ('c-1077', 'Omar Haddad', 'http://localhost:8180/realms/vantage-oidc', '6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d1a02');

INSERT INTO meter (id, customer_id, kind, address, reading, unit, read_on) VALUES
  ('E-20418', 'c-1041', 'Electricity', '4 Mill Lane',       18204, 'kWh', '14 December'),
  ('G-77310', 'c-1041', 'Gas',         '4 Mill Lane',        3921, 'm³',  '14 December'),
  ('E-20655', 'c-1077', 'Electricity', '19 Station Road',    7350, 'kWh', '16 December'),
  ('E-20656', 'c-1077', 'Electricity', '19 Station Road, garage', 912, 'kWh', '16 December');
