-- Maya and Omar are on call. Noor isn't. The iss and sub are Keycloak's, and the full
-- provider's; seed.sh rewrites them for the provider PROVIDER names.
INSERT INTO engineer (id, name, iss, sub) VALUES
  ('maya', 'Maya Lind',   'http://localhost:8180/realms/vantage-oidc', '6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d1a01'),
  ('omar', 'Omar Haddad', 'http://localhost:8180/realms/vantage-oidc', '6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d1a02');

INSERT INTO incident (id, title, service, opened_at, acknowledged_by) VALUES
  ('inc-41', 'Checkout answers 502 for one in ten requests', 'checkout', datetime('now', '-25 minutes'), NULL),
  ('inc-42', 'Search index is 40 minutes behind',            'search',   datetime('now', '-12 minutes'), NULL),
  ('inc-43', 'Nightly invoice export did not run',           'billing',  datetime('now', '-3 hours'),   'omar');
