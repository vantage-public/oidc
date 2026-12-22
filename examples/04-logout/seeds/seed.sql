-- No people here: each row in `person` is made at that person's first sign-in.
-- Today's visits start soon after the seeding, on a round five minutes.
WITH today (id, doctor, minutes, room, patient) AS (VALUES
  ('v-1', 'maya',  15, '2', 'Ida Bergström'),
  ('v-2', 'omar',  25, '4', 'Tomás Quintero'),
  ('v-3', 'maya',  60, '1', 'Ruth Okafor'),
  ('v-4', 'omar',  90, '2', 'Jun Watanabe'),
  ('v-5', 'maya', 150, '5', 'Elsie Marsh'),
  ('v-6', 'omar', 210, '4', 'Karim Nasser'))
INSERT INTO visit (id, doctor, starts, room, patient)
SELECT id, doctor,
       strftime('%Y-%m-%dT%H:%M:%SZ', (unixepoch() / 300 + 1) * 300 + minutes * 60, 'unixepoch'),
       room, patient FROM today;
