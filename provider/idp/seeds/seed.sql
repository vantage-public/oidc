-- The realms of ../../realm/*.json, as rows. What differs:
-- - No passwords: people sign in at the realm's idp-mock, which finds them by email.
-- - No client secrets. Every client's redirects are on 127.0.0.1 or localhost, so each is a public
--   client: it proves itself with PKCE, and "Continue as" stands before its code.
-- - Groups and roles are per client, in a grant row. A person has one role in a client, never
--   two and never none: without a row they are a `member` (lib/realm.rhai).
-- - The redirects are on 127.0.0.1, never groups.localhost: the provider takes only 127.0.0.1,
--   localhost and [::1] as this machine. A redirect after a logout is one of them too.

-- realm vantage-oidc
INSERT INTO vantage_oidc_person (id, username, email, name, email_verified) VALUES
  ('6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d1a01', 'maya', 'maya@example.com', 'Maya Lind',   1),
  ('6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d1a02', 'omar', 'omar@example.com', 'Omar Haddad', 1),
  ('6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d1a03', 'noor', 'noor@example.com', 'Noor Visser', 0),
  -- 09: a temp on the floor, whom the tests let mistype codes until the provider locks them out.
  ('6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d1a04', 'ines', 'ines@example.com', 'Ines Moreau', 1),
  -- 11: finance, who approves the payouts.
  ('6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d1a05', 'priya', 'priya@example.com', 'Priya Shah', 1);

INSERT INTO vantage_oidc_client (id, redirect_uris, backchannel_logout_uri, resource) VALUES
  ('sign-in',       'http://localhost:8101/callback http://127.0.0.1:8101/callback', NULL, NULL),
  ('groups',        'http://127.0.0.1:8102/callback', NULL, NULL),
  ('roastery',      'http://127.0.0.1:8103/callback', NULL, NULL),
  ('front-desk',    'http://127.0.0.1:8104/v1/callback http://127.0.0.1:8104/',
                    'http://127.0.0.1:8104/v1/backchannel-logout', NULL),
  ('energy-portal', 'http://127.0.0.1:8105/callback', NULL, NULL),
  -- 06: the members' agent, and the library it gets tokens for (`resource`).
  ('library-agent', 'http://localhost:8126/callback', NULL, NULL),
  ('library',       '', NULL, 'http://127.0.0.1:8106/mcp');

-- 09: two tools with no browser and no redirect, signed in with the device grant. `local_tool`
-- is the kind that may use it, and the only one that may ask for `offline_access`.
INSERT INTO vantage_oidc_client (id, redirect_uris, kind) VALUES
  ('label-printer', '', 'local_tool'),
  ('device-desk',   '', 'local_tool');

-- 10: expenses and the nightly reconciliation prove themselves with a service account token
-- (`proof_*`), so they aren't public clients. A client whose every redirect is on this machine
-- counts as public (CONCERNS.md C22), so expenses also lists the address it would have
-- deployed. Payroll is an API: tokens for it carry its address in `aud`.
INSERT INTO vantage_oidc_client (id, redirect_uris, kind, resource, proof_issuer, proof_subject) VALUES
  ('expenses',  'http://127.0.0.1:8110/callback https://expenses.example.com/callback', 'web',
                NULL, 'cluster', 'system:serviceaccount:finance:expenses'),
  ('reconcile', '', 'web', NULL, 'cluster', 'system:serviceaccount:finance:reconcile'),
  ('payroll',   '', 'web', 'http://127.0.0.1:8111/payroll', NULL, NULL);

-- 11: the payouts app, a public client here like 01 to 05.
INSERT INTO vantage_oidc_client (id, redirect_uris) VALUES
  ('payouts', 'http://127.0.0.1:8112/callback');

-- 12: the HR system, which provisions people over SCIM (`scim.callers`) and proves itself with
-- its platform's token, and the kitchen rota, a public client that hears of ended sessions.
-- Nobody in the rota is here: HR adds them.
INSERT INTO vantage_oidc_client (id, redirect_uris, backchannel_logout_uri, proof_issuer, proof_subject) VALUES
  ('hr',   '', NULL, 'people', 'system:serviceaccount:people:hr'),
  ('rota', 'http://127.0.0.1:8113/callback', 'http://127.0.0.1:8113/backchannel-logout', NULL, NULL);

-- 13: two old services that speak only SAML. Their entity ids are their metadata addresses.
INSERT INTO vantage_oidc_client (id, redirect_uris, saml_entity_id, saml_acs_url) VALUES
  ('wiki',     '', 'http://127.0.0.1:8115/saml/metadata', 'http://127.0.0.1:8115/saml/acs'),
  ('handbook', '', 'http://127.0.0.1:8116/saml/metadata', 'http://127.0.0.1:8116/saml/acs');

-- 15: the on-call desk, an MCP server. Its agents aren't here: an allowed metadata document
-- (`mcp_clients.allow` in api/vantage_oidc.yaml) may ask for tokens for it, with `resource`.
INSERT INTO vantage_oidc_client (id, redirect_uris, resource) VALUES
  ('incidents', '', 'http://127.0.0.1:8118/mcp');

INSERT INTO vantage_oidc_grant (id, client, person, caller, role, groups, delegate) VALUES
  -- 02: Keycloak's groups, as the groups of a grant in `groups`.
  ('g-groups-maya',   'groups',   '6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d1a01', NULL, 'member', '/stage-crew', 0),
  ('g-groups-omar',   'groups',   '6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d1a02', NULL, 'member', '/box-office', 0),
  -- 03: the client roles of `roastery`.
  ('g-roastery-maya', 'roastery', '6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d1a01', NULL, 'roaster', NULL, 0),
  ('g-roastery-omar', 'roastery', '6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d1a02', NULL, 'buyer',   NULL, 0),
  -- 06: the agent may ask for tokens for the library, as the person who signs in.
  ('g-library-agent', 'library',  NULL, 'library-agent', 'agent', NULL, 1),
  -- 09: Omar runs the floor, so the device desk (api/desk.yaml) lets him forget a printer.
  ('g-desk-omar',     'device-desk', '6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d1a02', NULL, 'supervisor', NULL, 0),
  -- 10: expenses may call payroll for the person signed in to it (`delegate`); the nightly
  -- reconciliation may call it as itself only.
  ('c-payroll-expenses',  'payroll', NULL, 'expenses',  'claims',     NULL, 1),
  ('c-payroll-reconcile', 'payroll', NULL, 'reconcile', 'reconciler', NULL, 0),
  -- 11: only Priya may see and approve payouts.
  ('g-payouts-priya', 'payouts', '6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d1a05', NULL, 'finance', NULL, 0),
  -- 13: Maya edits the wiki, Omar reads it. Anyone else is a `member` there.
  ('g-wiki-maya', 'wiki', '6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d1a01', NULL, 'editor', NULL, 0),
  ('g-wiki-omar', 'wiki', '6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d1a02', NULL, 'reader', NULL, 0);

-- realm emea
INSERT INTO emea_person (id, username, email, name) VALUES
  ('b3c0a1d4-7e52-4f0b-8a61-5d2c9e7f1b01', 'maya', 'maya@example.com', 'Maya Lind'),
  ('b3c0a1d4-7e52-4f0b-8a61-5d2c9e7f1b02', 'noor', 'noor@example.com', 'Noor Visser');
INSERT INTO emea_client (id, redirect_uris) VALUES
  ('equipment', 'http://127.0.0.1:8107/callback/emea');

-- realm america
INSERT INTO america_person (id, username, email, name) VALUES
  ('e8d2f6b7-1c49-4a3e-9b75-0f4a6c8d2e01', 'omar', 'omar@example.com', 'Omar Haddad');
INSERT INTO america_client (id, redirect_uris) VALUES
  ('equipment', 'http://127.0.0.1:8107/callback/america');

-- realm safe. No one-time codes: see the README of 08.
INSERT INTO safe_person (id, username, email, name) VALUES
  ('b7c1d9e4-6a25-4f38-8d10-3e5f7a9b1c01', 'maya', 'maya@example.com', 'Maya Lind'),
  ('b7c1d9e4-6a25-4f38-8d10-3e5f7a9b1c02', 'omar', 'omar@example.com', 'Omar Haddad');
INSERT INTO safe_client (id, redirect_uris) VALUES
  ('safe', 'http://127.0.0.1:8108/api/callback http://127.0.0.1:8108/');

-- realm kiosk (14): Dana runs the night shift; Aiko and Tomás clock in at the kiosk.
INSERT INTO kiosk_person (id, username, email, name) VALUES
  ('c3d4e5f6-0001-4a00-8000-000000000001', 'dana',  'dana@example.com',  'Dana Okoye'),
  ('c3d4e5f6-0001-4a00-8000-000000000002', 'aiko',  'aiko@example.com',  'Aiko Tanaka'),
  ('c3d4e5f6-0001-4a00-8000-000000000003', 'tomas', 'tomas@example.com', 'Tomás Ruiz');
INSERT INTO kiosk_client (id, redirect_uris) VALUES
  ('kiosk', 'http://127.0.0.1:8117/callback');
INSERT INTO kiosk_grant (id, client, person, role) VALUES
  ('g-kiosk-dana', 'kiosk', 'c3d4e5f6-0001-4a00-8000-000000000001', 'manager');
