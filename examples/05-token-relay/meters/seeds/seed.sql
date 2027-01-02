-- Noor isn't a customer. Each customer's account at the provider is a row in auth_method, which
-- seed.sh writes for the provider PROVIDER names.
INSERT INTO customer (id, name) VALUES
  ('c-1041', 'Maya Lind'),
  ('c-1077', 'Omar Haddad');

INSERT INTO meter (id, customer_id, kind, address, reading, unit, read_on) VALUES
  ('E-20418', 'c-1041', 'Electricity', '4 Mill Lane',       18204, 'kWh', '14 December'),
  ('G-77310', 'c-1041', 'Gas',         '4 Mill Lane',        3921, 'm³',  '14 December'),
  ('E-20655', 'c-1077', 'Electricity', '19 Station Road',    7350, 'kWh', '16 December'),
  ('E-20656', 'c-1077', 'Electricity', '19 Station Road, garage', 912, 'kWh', '16 December');
