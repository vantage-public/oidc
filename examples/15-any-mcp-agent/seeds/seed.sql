-- Maya and Omar are on call, with their accounts at the provider (idp/, http://127.0.0.1:8215,
-- where a person's id is their username). Noor has an account there, but isn't on the rota.
INSERT INTO engineer (id, name) VALUES
  ('maya', 'Maya Lind'),
  ('omar', 'Omar Haddad');

INSERT INTO auth_method (person, kind, subject, created_at) VALUES
  ('maya', 'http://127.0.0.1:8215', 'http://127.0.0.1:8215|maya', 1767225600),
  ('omar', 'http://127.0.0.1:8215', 'http://127.0.0.1:8215|omar', 1767225600);

INSERT INTO incident (id, title, service, opened_at, acknowledged_by) VALUES
  ('inc-41', 'Checkout answers 502 for one in ten requests', 'checkout', datetime('now', '-25 minutes'), NULL),
  ('inc-42', 'Search index is 40 minutes behind',            'search',   datetime('now', '-12 minutes'), NULL),
  ('inc-43', 'Nightly invoice export did not run',           'billing',  datetime('now', '-3 hours'),   'omar');
