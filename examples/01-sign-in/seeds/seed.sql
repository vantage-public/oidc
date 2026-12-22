INSERT INTO person (id, name, email, role) VALUES
  ('p-maya', 'Maya Lind',   'maya@example.com', 'admin'),
  ('p-noor', 'Noor Visser', 'noor@example.com', 'member'),
  ('p-theo', 'Theo Marsh',  'theo@example.com', 'member');

-- Omar has an account at the provider, but nobody invited him.
INSERT INTO invite (id, email, person_id) VALUES
  ('i-1', 'maya@example.com', 'p-maya'),
  ('i-2', 'noor@example.com', 'p-noor');

INSERT INTO tool (id, name, shelf, borrowed_by) VALUES
  ('t-1', 'Cordless drill',    'A1', 'Maya Lind'),
  ('t-2', 'Heat gun',          'A3', NULL),
  ('t-3', 'Label printer',     'C2', 'Theo Marsh'),
  ('t-4', 'Laser level',       'B1', NULL),
  ('t-5', 'Soldering station', 'B4', NULL),
  ('t-6', 'Thermal camera',    'C1', 'Noor Visser');
