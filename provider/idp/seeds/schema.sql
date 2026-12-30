-- Each realm's people, clients and grants: the provider's directory. The column names are the
-- ones `kind: idp` expects, so table/*.yaml needs no `columns:` remap. `username` is extra: the
-- tests find people by it, as in Keycloak. The four realms have the same three tables.
--
-- <realm>_person: id is the `sub` apps see (Keycloak's user id).
-- <realm>_client: id is the client_id; redirect_uris are space-separated, each exactly as the app
--   sends it; `resource` (RFC 8707) is the app's address, when tokens may be made for it.
--   A client that isn't public proves itself with a workload token: `proof_issuer` names the
--   API's `workload_issuers:` entry, `proof_subject` the token's `sub` (vantage_oidc only).
-- <realm>_grant: a person's grant in a client (`person`), or another client's (`caller`): an app
--   that calls this one, acting for the person when `delegate` is on. `groups` are
--   space-separated.
-- vantage_oidc_person.external_id (12): set by SCIM, the HR system's employee number. SCIM sees
--   only the people who have one, and writes no `username`.
-- vantage_oidc_client.saml_* (13): a client with both is a SAML service provider.

CREATE TABLE vantage_oidc_person (id TEXT PRIMARY KEY, username TEXT UNIQUE,
  email TEXT NOT NULL, name TEXT NOT NULL, active BOOLEAN NOT NULL DEFAULT 1,
  email_verified BOOLEAN NOT NULL DEFAULT 1, external_id TEXT UNIQUE);
CREATE TABLE vantage_oidc_client (id TEXT PRIMARY KEY, redirect_uris TEXT NOT NULL,
  active BOOLEAN NOT NULL DEFAULT 1, kind TEXT NOT NULL DEFAULT 'web',
  backchannel_logout_uri TEXT, resource TEXT, proof_issuer TEXT, proof_subject TEXT,
  saml_entity_id TEXT UNIQUE, saml_acs_url TEXT);
CREATE TABLE vantage_oidc_grant (id TEXT PRIMARY KEY, client TEXT NOT NULL, person TEXT,
  caller TEXT, role TEXT NOT NULL, groups TEXT, delegate BOOLEAN NOT NULL DEFAULT 0);

CREATE TABLE emea_person (id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE,
  email TEXT NOT NULL, name TEXT NOT NULL, active BOOLEAN NOT NULL DEFAULT 1,
  email_verified BOOLEAN NOT NULL DEFAULT 1);
CREATE TABLE emea_client (id TEXT PRIMARY KEY, redirect_uris TEXT NOT NULL,
  active BOOLEAN NOT NULL DEFAULT 1, kind TEXT NOT NULL DEFAULT 'web',
  backchannel_logout_uri TEXT, resource TEXT);
CREATE TABLE emea_grant (id TEXT PRIMARY KEY, client TEXT NOT NULL, person TEXT,
  caller TEXT, role TEXT NOT NULL, groups TEXT, delegate BOOLEAN NOT NULL DEFAULT 0);

CREATE TABLE america_person (id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE,
  email TEXT NOT NULL, name TEXT NOT NULL, active BOOLEAN NOT NULL DEFAULT 1,
  email_verified BOOLEAN NOT NULL DEFAULT 1);
CREATE TABLE america_client (id TEXT PRIMARY KEY, redirect_uris TEXT NOT NULL,
  active BOOLEAN NOT NULL DEFAULT 1, kind TEXT NOT NULL DEFAULT 'web',
  backchannel_logout_uri TEXT, resource TEXT);
CREATE TABLE america_grant (id TEXT PRIMARY KEY, client TEXT NOT NULL, person TEXT,
  caller TEXT, role TEXT NOT NULL, groups TEXT, delegate BOOLEAN NOT NULL DEFAULT 0);

CREATE TABLE safe_person (id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE,
  email TEXT NOT NULL, name TEXT NOT NULL, active BOOLEAN NOT NULL DEFAULT 1,
  email_verified BOOLEAN NOT NULL DEFAULT 1);
CREATE TABLE safe_client (id TEXT PRIMARY KEY, redirect_uris TEXT NOT NULL,
  active BOOLEAN NOT NULL DEFAULT 1, kind TEXT NOT NULL DEFAULT 'web',
  backchannel_logout_uri TEXT, resource TEXT);
CREATE TABLE safe_grant (id TEXT PRIMARY KEY, client TEXT NOT NULL, person TEXT,
  caller TEXT, role TEXT NOT NULL, groups TEXT, delegate BOOLEAN NOT NULL DEFAULT 0);

-- 14: the night shift's kiosk, a realm of its own on `localhost` (api/kiosk.yaml).
CREATE TABLE kiosk_person (id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE,
  email TEXT NOT NULL, name TEXT NOT NULL, active BOOLEAN NOT NULL DEFAULT 1,
  email_verified BOOLEAN NOT NULL DEFAULT 1);
CREATE TABLE kiosk_client (id TEXT PRIMARY KEY, redirect_uris TEXT NOT NULL,
  active BOOLEAN NOT NULL DEFAULT 1, kind TEXT NOT NULL DEFAULT 'web',
  backchannel_logout_uri TEXT, resource TEXT);
CREATE TABLE kiosk_grant (id TEXT PRIMARY KEY, client TEXT NOT NULL, person TEXT,
  caller TEXT, role TEXT NOT NULL, groups TEXT, delegate BOOLEAN NOT NULL DEFAULT 0);
