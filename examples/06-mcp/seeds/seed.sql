-- Noor has no library card. Each member's account at the provider is a row in auth_method,
-- which seed.sh writes for the provider PROVIDER names.
INSERT INTO member (id, name) VALUES
  ('m-318', 'Maya Lind'),
  ('m-402', 'Omar Haddad');

INSERT INTO loan (id, member_id, title, author, due_on, reserved) VALUES
  ('l-7001', 'm-318', 'The Left Hand of Darkness', 'Ursula K. Le Guin', date('now', '+3 days'),  FALSE),
  ('l-7002', 'm-318', 'Piranesi',                  'Susanna Clarke',    date('now', '+5 days'),  TRUE),
  ('l-7003', 'm-318', 'The Summer Book',           'Tove Jansson',      date('now', '+12 days'), FALSE),
  ('l-7004', 'm-402', 'Kitchen',                   'Banana Yoshimoto',  date('now', '+8 days'),  FALSE);
