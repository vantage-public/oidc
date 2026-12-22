-- `sub` is the id each person has in provider/realm/vantage-oidc.json. Noor has no library card.
INSERT INTO member (id, name, iss, sub) VALUES
  ('m-318', 'Maya Lind',   'http://localhost:8180/realms/vantage-oidc', '6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d1a01'),
  ('m-402', 'Omar Haddad', 'http://localhost:8180/realms/vantage-oidc', '6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d1a02');

INSERT INTO loan (id, member_id, title, author, due_on, reserved) VALUES
  ('l-7001', 'm-318', 'The Left Hand of Darkness', 'Ursula K. Le Guin', date('now', '+3 days'),  FALSE),
  ('l-7002', 'm-318', 'Piranesi',                  'Susanna Clarke',    date('now', '+5 days'),  TRUE),
  ('l-7003', 'm-318', 'The Summer Book',           'Tove Jansson',      date('now', '+12 days'), FALSE),
  ('l-7004', 'm-402', 'Kitchen',                   'Banana Yoshimoto',  date('now', '+8 days'),  FALSE);
