-- No people here: each row in `person` is made at that person's first sign-in.
INSERT INTO crew (id, name) VALUES
  ('/stage-crew', 'Stage crew'),
  ('/box-office', 'Box office');

INSERT INTO shift (id, crew_id, starts, show, work) VALUES
  ('s-1', '/stage-crew', '2027-01-08T09:00', 'The Paper Lighthouse', 'Unload and build the set'),
  ('s-2', '/stage-crew', '2027-01-08T14:00', 'The Paper Lighthouse', 'Hang and focus lights'),
  ('s-3', '/stage-crew', '2027-01-09T13:00', 'The Paper Lighthouse', 'Technical rehearsal'),
  ('s-4', '/box-office', '2027-01-09T17:00', 'The Paper Lighthouse', 'Open the ticket window'),
  ('s-5', '/stage-crew', '2027-01-09T18:30', 'The Paper Lighthouse', 'Opening night'),
  ('s-6', '/box-office', '2027-01-09T22:00', 'The Paper Lighthouse', 'Count the takings'),
  ('s-7', '/box-office', '2027-01-10T10:00', 'Small Hours',          'Answer the booking line'),
  ('s-8', '/stage-crew', '2027-01-11T17:00', 'Small Hours',          'Sound check');
