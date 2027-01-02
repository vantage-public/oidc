INSERT INTO person (id, name, email, role) VALUES
  ('p-maya', 'Maya Lind',   'maya@example.com', 'admin'),
  ('p-noor', 'Noor Visser', 'noor@example.com', 'member'),
  ('p-theo', 'Theo Marsh',  'theo@example.com', 'member');

-- The invites: a way in for each person, waiting for the account with that verified email.
-- Omar has an account at the provider, but nobody invited him.
INSERT INTO auth_method (id, person, kind, email, created_at) VALUES
  ('i-1', 'p-maya', 'login', 'maya@example.com', 1767225600),
  ('i-2', 'p-noor', 'login', 'noor@example.com', 1767225600);

INSERT INTO tool (id, name, shelf, borrowed_by) VALUES
  ('t-1', 'Cordless drill',    'A1', 'Maya Lind'),
  ('t-2', 'Heat gun',          'A3', NULL),
  ('t-3', 'Label printer',     'C2', 'Theo Marsh'),
  ('t-4', 'Laser level',       'B1', NULL),
  ('t-5', 'Soldering station', 'B4', NULL),
  ('t-6', 'Thermal camera',    'C1', 'Noor Visser');
