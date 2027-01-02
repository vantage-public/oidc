-- No people here: each person, and the auth_method row for their account, is made at their
-- first sign-in.
INSERT INTO equipment (id, branch, name, taken_by) VALUES
  ('e-1', 'emea',    'Laptop, 14 inch, UK keyboard',     NULL),
  ('e-2', 'emea',    'Laptop, 14 inch, German keyboard', NULL),
  ('e-3', 'emea',    'Monitor, 27 inch',                 'Ines Duarte'),
  ('e-4', 'emea',    'Power adapter, type G',            NULL),
  ('a-1', 'america', 'Laptop, 16 inch, US keyboard',     NULL),
  ('a-2', 'america', 'Monitor, 32 inch',                 NULL),
  ('a-3', 'america', 'Conference speaker',               'Carlos Reyes'),
  ('a-4', 'america', 'Power adapter, type B',            NULL);
