-- No people here: each row in `person` is made at that cook's first sign-in.
INSERT INTO shift (id, day, starts, station, cook) VALUES
  ('s-1', 'Monday',    '07:00', 'Breakfast line', 'Lucas Ferreira'),
  ('s-2', 'Monday',    '15:00', 'Grill',          'Sara Nyberg'),
  ('s-3', 'Tuesday',   '07:00', 'Pastry',         'Sara Nyberg'),
  ('s-4', 'Wednesday', '15:00', 'Grill',          'Lucas Ferreira'),
  ('s-5', 'Thursday',  '11:00', 'Prep',           'Lucas Ferreira');
