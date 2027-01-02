# Concerns

What came up while making `PROVIDER=idp` stand in for Keycloak. First tested with vantage-server 9d708e4 and vantage-lib 4b01bd1, built with `--all-features`, against a shared provider and its mocks; checked again when each example got a provider of its own (`idp/` and `keycloak/` in its folder). Paths to `vantage-lib/` and `vantage-server/` are in those repositories. Each concern has the example it showed up in, what happened, and a suggestion. The numbers are the ones the skipped tests name. A retired concern keeps its number.

## C1. One port for each realm

Example: 07.

Keycloak serves many realms under one address, as `/realms/<name>`. A Vantage provider's routes are at the root of its listener, so its issuer has no path, and one vantage-server API is one issuer. Each example now has its own provider on 82NN, so this shows only in 07: its two branches are two `kind: idp` APIs of one project in one process, EMEA on 127.0.0.1:8207 and America on 127.0.0.1:8257.

Suggestion: let one vantage-server serve several `kind: idp` APIs, each under a path, with the issuer including the path.

## C2. `*.localhost` isn't loopback

Examples: none now. 02 and 03 now run on `127.0.0.1` with both providers (their READMEs say so); 07 and 08 use `localhost` and `127.0.0.1`, and no example has a `*.localhost` name any more.

`is_loopback_uri` in `vantage-lib/vantage-idp/src/directory.rs` accepts only `localhost`, `127.0.0.1` and `[::1]`, so a redirect to `http://groups.localhost:8102/callback` is refused. The browser resolves `*.localhost` to loopback (RFC 6761). With Vantage's provider the apps run at `http://127.0.0.1:<port>`, so they share cookies across ports again, the thing the `*.localhost` names were there to stop. The tests run one app at a time, so they don't show it.

Suggestion: count `*.localhost` as loopback, as browsers do.

## C3. The app has no public-client mode

Retired: every app of an example's provider that has a secret (`client_secret` in `idp.apps`) is confidential now, and the provider checks the secret as Keycloak does. The apps that have no secret (06's `library-agent`, 09's printer and desk, 15's agent) are public on purpose and don't send one.

Examples: all.

Not so in 01 any more: `idp.apps` takes a `client_secret`, and 01's provider checks the app's secret as Keycloak does.

The brief asks for clients without secrets (public, PKCE). The IdP's clients have no secret column, and a public client ignores `client_secret`. But the app's `oidc_providers` entry needs `client_secret` or `assertion_file` (`vantage-lib/vantage-spec/src/kinds/oidc.rs`). Discovery doesn't offer `client_secret_basic`, so the app sends the secret in the form body, and the IdP drops it silently. The app's login cookie key is also derived from the secret. So the examples keep `SECRET_OIDC_CLIENT`, and the comments in each `start.sh` say it's ignored.

Suggestion: a `token_auth: none` (PKCE only) mode in the RP, with a cookie key of its own. Or have the IdP refuse a secret sent to a public client instead of ignoring it.

## C4. An idp-mock's emails are always verified, and the setting is dropped silently

Retired: no example runs on an idp-mock any more.

Retired for 01: it signs in at its own provider (`examples/01-sign-in/idp/`), where Noor's row has `email_verified: false`, and no longer runs on an idp-mock. The mock's behaviour is unchanged.

Example: 01 (`test_an_unverified_email_is_turned_away`, skipped on idp-mock).

The mock sets `email_verified: true` for everyone. An identity with `email_verified: false` passes the spec check, because the check's list of reserved claims (`vantage-lib/vantage-spec/src/kinds/api/idp.rs:124`, 16 names) is shorter than the engine's (`vantage-lib/vantage-idp/src/engine.rs:35`, 29 names, including `email_verified`, `roles`, `groups`, `name`). The engine then drops it without a word. With `idp`, Noor's row has `email_verified = 0`, and 01 turns her away as with Keycloak.

Suggestion: use one list in both places, so the check refuses a reserved claim. Let a mock identity set `email_verified`.

## C5. An idp-mock's people are fixed

Retired: no example runs on an idp-mock any more, and every provider of an example's own has an admin desk (83NN) where the tests change people (`pages.Provider.change_person`).

Examples: 01 (changed email), 02 (leaving and joining groups).

Retired for 01: its provider's project has an admin desk (`idp/api/admin.yaml`, a `kind: rest` API on 8301 with a demo token), and the test changes the email there, as at Keycloak's admin API. Examples that move to their own provider do the same (`pages.Provider.change_person`).

Retired for 02: groups are a `groups` list on the person row, changed on the admin desk (`change_person(groups=…)`).

A mock's identities are in its API file. Nothing changes them while it runs, and it has no admin API. Tests that changed a person at the provider were skipped there. With the shared `idp` they changed rows in its SQLite directory and passed.

Suggestion: none for the mock. That's what a mock is.

## C6. One role per grant, never none

Retired: 03's provider keeps `roles` as a list on the person and sends it from the `claims` hook. Maya can hold both roles, Noor has none, and `give_role` runs on both providers.

Example: 03 (`give_role`, skipped on idp and idp-mock).

A grant row has one `role`. A mock takes the first of an identity's `roles`, or `member`. Keycloak can give Maya `roaster` and `buyer` together. Vantage's provider can't, and Noor, who has no role at Keycloak, gets `member`. The app doesn't know `member`, so the other tests pass.

Suggestion: allow a list of roles in a grant (and on a mock identity), or several grant rows for one client and person.

## C7. `resource` and audiences

Retired for 05 and 06. 05: `audience: [meters]` on `energy-portal`; `METERS_AUDIENCE` is gone, and the API takes `meters` on both providers. 06: `library-agent` has the MCP URL in `audience:`, `resource` works, and the token's `aud` is the MCP address on both.

Examples: 05, 06.

An `idp-mock` has no `client_by_resource`, so any `resource` gets `error=invalid_target` ("unknown resource"), checked with curl. MCP clients such as Claude Code send `resource` (RFC 8707). So on the mock, 06's test agent left it out and the API took `aud = library-agent` (`MCP_AUDIENCE`).

05 had no audience mapper to match Keycloak's `meters`. `aud` was the client the token was made for, so `METERS_AUDIENCE` was `energy-portal`: the meters API took any token made for the portal.

Suggestion: let a mock accept any loopback `resource` and put it in `aud`. Document how to get a token for another API from the IdP.

## C8. No one-time code, and acr can't stand in

Retired: 08's provider has one-time codes of its own (`kind: otp` methods, Maya's seeded phone `m-maya-otp`), and after a code its ID token's `amr` is `["pwd", "otp"]`, as at Keycloak. The safe opens on both providers.

Example: 08 (two tests skipped on idp and idp-mock; one IdP-only test checks the safe stays shut).

The shared IdP had no OTP, so no `amr` had `otp`. A mock sent `["mock"]`. With `idp`, `amr` came from the upstream (`vantage-lib/vantage-idp/src/upstream.rs:856`, default `["fed"]`). On `idp`, `acr` came only from `acr_map` or a policy, which can't see whether a second factor was used. The app's check `contains("otp")` is Keycloak's value. Entra and Google don't send it either.

Suggestion: let a mock identity set `amr` and `acr` (for example `amr: [pwd, otp]`), so step-up apps can be tested.

## C9. The IdP's cookies aren't tied to a port

Example: 07 (seen in code, not reproduced).

`idp_sso` and `idp_pending` (`vantage-lib/vantage-idp/src/http.rs:1002-1012`) are set with `Path=/`, and cookies don't care about the port. The shared setup kept each IdP and its upstream mock on different hosts for this. Each example's provider now has no upstream, so only 07 has two providers on one host: EMEA on 127.0.0.1:8207 and America on 127.0.0.1:8257. In one browser, a sign-in at one would overwrite the other's cookies.

Suggestion: name the cookies after the issuer, or let the API set a cookie name.

## C10. No admin end-session

Retired: 04's provider project has `idp/action/end_sessions.yaml` (`idp::end_all`), served as `POST /admin/end-sessions/{person}` on its admin desk; the test ends Maya's sessions there, and the back-channel logout reaches the console.

Example: 04.

The Keycloak tests end a session with its admin API. The IdP had no way to end a session from outside the process. The test used the end-session endpoint with `id_token_hint` and no cookie. That ended the session and queued the back-channel call through the outbox, so the test passed, but it was a sign-out, not an admin act.

Suggestion: an admin route or action to end a person's sessions, which also sends back-channel logout.

## C11. An idp-mock has no back-channel logout

Retired for 04: no example runs on an idp-mock any more.

Example: 04 (`test_signing_out_at_the_provider_closes_the_console`, skipped on idp-mock).

The mock's clients are made up from the request and have no `backchannel_logout_uri`, so signing out at the mock never reaches the app. The spec for `idp-mock` says it stands in for a real provider. With `idp`, `front-desk` has the URI, and the test passes.

Suggestion: let a mock take a back-channel address for each client id, or call `<redirect origin>/v1/backchannel-logout` when the app asks for it.

## C12. The `keep_tokens` warning is wrong here

Example: 05.

With both providers, vantage-server logs a WARN that `keep_tokens` gets no refresh token and to add `offline_access` (`vantage-server/crates/server/src/oidc_start.rs`). The refresh token comes anyway, and renewing works (05 passes). The warning is based on the scope, not on what the provider gives.

Suggestion: warn only when a sign-in comes back without a refresh token.

## C13. Seeds linked to Keycloak accounts

Examples: 05, 06.

05 and 06 link customers and members by `auth_method` rows (kind = issuer, subject = `iss|sub`), which `seed.sh` writes for `PROVIDER`; Keycloak users have fixed ids in each realm file. `start.sh` seeds again when `PROVIDER` changes. Before, the seeds were linked by Keycloak's `iss` and `sub` only, and 05 failed 3 of 4 tests elsewhere with `KeyError: 'data'`.

Suggestion: none for the framework. Apps that link people ahead of time should say which provider the link is for.

## C14. The default link needs a verified email in the directory

Example: 01 with `idp`.

Retired: 01's provider signs people in with a password, with no upstream, so there is nothing to link. Noor gets in at the provider, and the app turns her away because her email isn't verified, as with Keycloak.

The IdP's default first sign-in links an upstream account to a directory person only when the email is verified there too. Noor's is not, on purpose, so she couldn't sign in at all, and the app never got to turn her away. The shared provider had an `on_first_sign_in` hook that linked by email, as Keycloak would.

Suggestion: say so in the IdP docs, and give the hook an example.

## C15. Compose project name is shared between checkouts

Retired: `provider/compose.yaml` has `name: vantage-oidc-provider`, so the project name no longer comes from the folder. `COMPOSE_PROJECT_NAME` still overrides it, for a second checkout.

Examples: all with Keycloak.

`provider/compose.yaml` gets its project name from the folder, `provider`, so two checkouts of this repo use the same container. I ran Keycloak with `COMPOSE_PROJECT_NAME=architect-idp-oidc-keycloak` so as not to touch the owner's container. In one test run I forgot the variable. Compose then recreated the owner's stopped container `vantage-oidc-provider-keycloak-1`. It couldn't start, because my container had port 8180, so it is left in the state "Created". Any changes made inside the old container are gone.

Suggestion: set `name: vantage-oidc` in the compose file, or document the variable.

## C16. "Continue as" on every sign-in

Examples: 06 (`library-agent`), 09 and 15, the only public apps left.

Not seen in the other examples any more: their apps are confidential clients (`client_secret` or `client_assertion` in `idp.apps`), and the provider goes straight back to them after the password.

A public client gets a "Continue as" page whenever the person didn't choose on the IdP's own picker. With a single upstream they never do, so every sign-in needs one more press. Keycloak goes straight back when the session is already there. The tests press it (`pages.Provider.through`).

Suggestion: skip the page when a client is first-party, or make it a client setting.

## C17. `idp::` functions reach only the provider in their own process

Retired: 09's device desk is another API of its provider's project (`idp/api/desk.yaml`, on 8309), an ordinary REST API over the methods table that takes the provider's own tokens (`issuer: self`). It calls no `idp::` function.

Example: 09 (the device desk; two tests skipped on keycloak and idp-mock).

The brief asks for a supervisor action that calls `idp::forget_device`. The functions look up the provider in a registry inside the process (`vantage-lib/vantage-idp/src/script.rs`, keyed by backend), and a `kind: idp` API can't have `actions:` or `routes:` (`vantage-lib/vantage-spec/src/kinds/api/idp.rs:20`). The provider has no HTTP route that ends a session or lists sessions either. So the floor app, a process of its own, can't forget a printer. The desk was a `kind: rest` API in the shared provider's project, served by the same vantage-server. That works because `--api a=… --api b=…` installs the `idp::` extension for the whole process. `vantage-server/crates/server/src/idp.rs` (`ScriptSlot`) notes that with IdPs on several backends, bodies reach only the first. An `idp-mock` gets no `idp::` functions at all.

Suggestion: an admin API on the provider (sessions, forget a device, end a person's sessions), taken with a `client_credentials` token, so an app in another process can do this. Or let a `kind: idp` API carry actions.

## C18. A device's offline session is named after the phone that approved it

Retired: 09's desk lists a printer by who approved it and when, from its methods row, not by the session's device name. Two printers one person approved still look alike apart from their times (09's README says so).

Example: 09.

`idp::sessions` gives an offline session's `device_name`. For the device grant, that is the `User-Agent` of the browser that approved the code (`vantage-lib/vantage-idp/src/http.rs:1847`, `engine.rs:2982`), with the client id when there is none. The printer's own `User-Agent` (`label-printer/1.0`) at `/device_authorization` is not kept. So the desk showed "approved on Mozilla/5.0 (iPhone…)".

Suggestion: keep the device's `User-Agent` from `/device_authorization` as the session's name, and the approver's browser beside it.

## C19. Over REST, someone the app turns away gets the same 401 as a bad token

Example: 09 (Noor's printer, Maya at the desk).

When the session's `first_sign_in` hook refuses an account with a reason (`application.yaml`: `#{ refuse: "You aren't on the pickers list yet. …" }`), the REST answer is `401 invalid credentials`, with `WWW-Authenticate: Bearer`. The reason goes only to MCP, as a 403 (`vantage-server/crates/server/src/rest/problem.rs:49`, `rest/auth.rs:98`). A device can't tell "sign in again" from "this person may not use me". A printer that signs in again on a 401 would show code after code. `printer.py` doesn't sign in again on a 401, and the test expects the 401.

Suggestion: answer a valid token whose holder is refused with 403 and the reason on REST too, as on MCP.

## C20. An `auth: oidc` session can't read its own identity row

Retired: 09 now declares `session.identity: picker` and `session.methods: auth_method` in `application.yaml`, and takes the name at sign-in as a session field (`picker_name: { from: person.name }`), the documented form. `action/print_label.yaml` reads `session.picker_name` and reads no identity row, and the `resolve` action is gone. Whether `session.identity` now works in an action wasn't checked again.

Example: 09.

In `action/print_label.yaml`, `session.identity(session.picker_id)` is refused: "only an action listed in `session.signed_out`, or the identity's own session, may read identity `p-21`". So is `table("picker")`. In the `resolve` action, `session.identity` "can't be called here; read the identity table instead", and `table("picker")` works there. So `picker.yaml` copies the name into a session field, `picker_name`.

Suggestion: count the row `resolve` returned as the session's own identity, so `session.identity` works for it.

## C21. Offline sessions are lost when the provider restarts

Example: 09.

09's provider keeps its tables on a `memory` datasource (`idp/datasource/memory.yaml`), so the memory datasource loses printers at restart: the printer's sign-in survives restarts of the printer, not of the provider, and afterwards every printer shows a code again. The offline session is meant to last 30 days. A `surreal-db` datasource keeps them; the provider refuses SQL stores for these tables.

Suggestion: say in the docs that offline sessions need a `surreal-db` store, or let a single-process demo use SQLite.

## C22. A client with only local redirects is public, and can't prove itself

Retired: 10's apps prove themselves with `client_assertion` and list their `grant_types` in `idp.apps`, which makes them confidential whatever their redirects. 10 passes 10/10 on `idp`.

Example: 10 (worked round; seen in the code).

`Client::is_public` (`vantage-lib/vantage-idp/src/directory.rs:113`) made a client public when every redirect is on 127.0.0.1, localhost or [::1]. A public client skips the proof (`engine.rs:1896`) and may not use `client_credentials` or token exchange (`engine.rs:1997`). The `proof_issuer` and `proof_subject` of such a client were ignored, and nothing said so. The shared seed worked round it by giving `expenses` an `https://` redirect too.

Suggestion: count a client with `proof_issuer` as confidential whatever its redirects, or give the clients table a `public` column. At the least, warn about a public client with a `proof_*`.

## C23. A Vantage app can't ask for these tokens

Example: 10.

The provider side is all there. The client side isn't: vantage-backend has no token exchange and no `client_credentials` with a workload assertion. An `api-client` datasource's `auth` is a bearer token, either fixed or from `oauth2_login` (an authorization-code login, `vantage-backend/src/connect/oauth2.rs`). `assertion_file` exists only for `oidc_provider`'s own code exchange (`vantage-lib/vantage-spec/src/oidc.rs:38`). So 05 relays the person's token as it is. Here, the expense app and the reconciliation are Python (`expenses/app.py`, `reconcile.py`), and only payroll is Vantage.

Suggestion: `api-client` auth types for both: `token_exchange` (subject `${session.access_token}`, a `resource`, the app's `assertion_file`) and `client_credentials` (`resource`, `assertion_file`), with the token cached until it expires.

## C24. A `resource` without a path gets a slash in `aud`

Example: 10.

With payroll's `resource` `http://127.0.0.1:8410`, and the apps asking for exactly that, the token's `aud` was `http://127.0.0.1:8410/`. Payroll's `trust: audience: http://127.0.0.1:8410` refused it ("the token's `aud` has no audience that `trust:` has"). So payroll moved to `/payroll` (`payroll/api/payroll.yaml`). The provider parses the resource as a URL (`parse_resource`), and the URL parser writes an empty path as `/`.

Suggestion: write `aud` as the client row has it, or have `trust:` compare URL audiences after the same normalisation.

## C25. Apps calling apps need the full provider

Example: 10 (IdP-only: no `keycloak/` folder, `start.sh` refuses `PROVIDER=keycloak`, and the tests skip there).

Keycloak has token exchange, but it writes no `act`, and it needs a preview feature to take a Kubernetes token as a client's proof. With client secrets instead, the example would lose both of its points: no secrets, and `act` in payroll's log.

Suggestion: none for the framework. Revisit when Keycloak's token exchange writes `act`.

## C26. A Vantage app asks every sign-in for the same thing

Retired: an action's `step_up:` (with `acr`, `details:` and a `when`) sends the browser back to the provider with `max_age=0` and `acr_values`, and Vantage checks the new ID token against the session before the action runs. 11's payouts are a Vantage action now.

Example: 11 (the payouts app was Python).

An `oidc_providers` entry has one fixed `authorize_params` (`vantage-lib/vantage-spec/src/oidc.rs:56`), sent with every sign-in. So a Vantage app couldn't sign someone in normally and then ask the provider for `max_age=0` or `acr_values=mfa` before one action. A second entry for the same provider with stronger `authorize_params` isn't allowed either: the server refuses an issuer URL written twice (`vantage-server/crates/server/src/oidc_start.rs:494`, `repeated_issuers`).

Suggestion: a step-up route that adds `max_age=0` and `acr_values`, checks `acr` and `auth_time` in the new ID token against the session's `sub`, and lets an action require them.

## C27. Behind the idp-mock, no sign-in has an acr

Retired: 11's provider signs people in with a password, and `acr_values=mfa` adds a one-time code (`require("otp")` in its policy); its `claims` hook then sends `acr: mfa`. No mock is involved. 11 passes 11/11 on `idp`.

Example: 11 (one test checked the refusal, on `idp` only).

In the shared setup, an upstream's `acr` counted only through its `acr_map` (`vantage-lib/vantage-idp/src/upstream.rs:857`), and the idp-mock never sent one, because a mock's `acr_levels` are empty and a mock takes no `policy` (`vantage-lib/vantage-spec/src/kinds/api/idp.rs:80`). So with `acr_values=mfa` the provider refused the sign-in (`upstream.rs:969`), while its discovery document still said `acr_values_supported: ["pwd", "mfa"]`.

Suggestion: let a mock identity say how it signed in (`acr: mfa`, `amr: [pwd, otp]`).

## C28. Switching someone off over SCIM sends the back-channel logouts late

Retired: SCIM deactivation ends sessions at the write; 12 shows the rota logged out within 3 s.

Example: 12 (worked round in `hr/hr.py fire`, which made one more token request).

Deactivation runs `end_all(person, "scim")` (`vantage-lib/vantage-idp/src/scim.rs:879`). That ends the SSO sessions and queues a back-channel logout for each app in the outbox (`engine.rs:4251`, `queue_backchannel`). Only `/token`, `/revoke` and `/logout` started the delivery (`IdpApi::kick_outbox`, `http.rs:726`), and the SCIM handler didn't. So the rota kept Lucas signed in after he was fired, until an unrelated request to `/token`.

Suggestion: kick the outbox at the end of every SCIM request that ended a session, and from any `idp::` script function that does.

## C29. SCIM needs the full provider

Example: 12 (IdP-only).

12 is IdP-only: no `keycloak/realm.json`. Keycloak 26.8.4 lists a `scim-api` feature (on by default), not tried here (`/realms/<realm>/scim/v2` answered 404 without further setup).

Suggestion: none for the framework. A Keycloak realm for 12 over its `scim-api` feature could be a follow-up.

## C30. No SAML in the mock

Retired: no example runs on an idp-mock any more. 13 runs on its own provider and on Keycloak, 9/9 on both.

Example: 13 (`start.sh` refused `idp-mock`; every test skipped there).

`saml:` is a `kind: idp` setting (`vantage-lib/vantage-spec/src/kinds/api/idp.rs:85`), and a SAML service provider is a client row with `saml_entity_id` and `saml_acs_url`. A mock has neither.

Suggestion: let a mock take a `saml_sps:` list (entity id → ACS URL) and answer with its identities, as it does for OIDC clients.

## C31. With `store: memory`, persistent NameIDs change at every restart

Example: 13 (seen by hand; the tests don't restart the provider).

On a `memory` datasource the SAML key and NameID salt are new at each restart; on `surreal-db` they persist (sealed in the `key` table). The salt is "made on the first start and kept sealed in the `key` table … never rotated" (`vantage-lib/vantage-idp/src/saml/keys.rs:290`, row `saml-nameid-salt`). 13's provider keeps its tables in memory (`idp/datasource/memory.yaml`), so after a restart every service provider sees new NameIDs: Maya's at the wiki was `eeqiO61r…` before a restart and `UQuPVjTw…` after. A service that keys accounts by NameID would make her a second account. The signing certificate is new at each start too, so a service provider has to fetch the metadata again (`sp/app.py` reads it at its own start). 13's README says so.

Suggestion: warn at start that persistent NameIDs won't survive a restart with `saml:` on a `memory` store. Or let the salt (and the signing keys) come from `keys_secret`, as the sealing key does.

## C32. Passkeys need an issuer on a host name, and the demo's realms are on 127.0.0.1

Retired: 14 has its own provider, on `http://localhost:8214` (`IDP_ISSUER` in its `start.sh`), with no upstream, so nothing else has to share its host.

Example: 14 (worked round with a realm of its own, `kiosk`, on `localhost`).

A passkey's RP id is the issuer's host, and there is no override: `passkeys:` with an IP issuer is refused at load ("need an issuer with a host name; a passkey can't be bound to an IP address", `vantage-lib/vantage-spec/src/kinds/api/idp.rs:286`, and `vantage-lib/vantage-idp/src/passkeys.rs:179`). That is right for WebAuthn, but every shared realm was on 127.0.0.1, so that the provider and its idp-mock on `localhost` kept apart cookies (C9).

Suggestion: say in the passkeys docs that a local demo needs `localhost` (or a `*.localhost` name), and that an upstream must then be on another host name.

## C33. Passkeys are the full provider's only

Example: 14 (IdP-only).

14 is IdP-only. Keycloak 26.8.4 takes the software authenticator (passwordless registration and usernameless sign-in checked); blockers are emailed-only enrolment links, no `amr` by default, and the desk would be its admin API.

Suggestion: Keycloak's passwordless flow could be a follow-up example.

## C34. With `store: memory`, every passkey is gone at a restart

Retired: passkeys and enrolment links are rows in 14's provider store, and 14's README says a `memory` datasource loses them at a restart (a `surreal-db` one keeps them).

Example: 14 (seen by hand; the tests restart nothing).

Passkeys are `Role::Credential` rows in the provider's store (`vantage-lib/vantage-idp/src/passkeys.rs:377`), and so are the enrolment links. On `store: memory` a restart takes them all, without a word: staff whose passkey is gone get "That didn't work.", as for a broken one, and need a new link.

Suggestion: warn at start when `passkeys:` runs on `store: memory`, or refuse it outside a `local` profile.

## C35. `idp::sessions` and `idp::forget_device` need a client filter

Retired: 09's desk lists and forgets printers through the methods table; it doesn't call `idp::sessions` or `idp::forget_device`.

Example: 09 (the shared provider's desk actions).

`idp::sessions(person)` lists one person's sessions, so the desk found the printers' sessions by looping over every person and every session of each, keeping those of client `label-printer`. Forgetting one looped the same way to check that the id was a printer's before `idp::forget_device` ended it. Both were O(people) store reads per request.

Suggestion: let `idp::sessions` take a client filter (all sessions of one client, across people), and let `idp::forget_device` take the client the session must belong to.

## C36. The full provider's metadata-document clients can't be tried on one machine

Retired: a provider whose issuer is on loopback takes loopback `http://` documents, so 15's Night Owl (`http://127.0.0.1:8415/client.json`) signs in at 15's provider on 8215, with PAR and `resource`. 15 passes 7/7 on `idp`.

Example: 15 (the whole sign-in ran at the idp-mock only).

`mcp_clients.allow` took only exact `https://` URLs (`vantage-lib/vantage-spec/src/kinds/api/idp.rs:270`), and the provider fetched them with the system's trust store. A local agent's document over https needed a certificate this machine trusts, which this demo can't add. So the provider refused Night Owl's document with `invalid_client`, "unknown or inactive client", with nothing in the provider's log to say why.

Suggestion: log `client_metadata_refused` with its reason by default.

## C37. At an idp-mock, an MCP server takes tokens for one agent at a time

Retired: no example runs on an idp-mock any more; at 15's provider the token's `aud` is the desk's address.

Example: 15 (`start.sh` set `MCP_AUDIENCE` to Night Owl's document URL for `idp-mock`).

The mock refused `resource` (C7), so a metadata-document client's access token had `aud` = its client id, the document's URL. An MCP server that wants tokens made for it couldn't name itself, so it had to list each agent by its URL.

Suggestion: let the mock take `resource` for any loopback URL and put it in `aud`, as it takes any loopback document.

## C38. No metadata-document clients at Keycloak here

Example: 15 (IdP-only).

Keycloak 26.8.4 has CIMD and resource-indicators as experimental features, off; enabling them needs `--features=cimd,resource-indicators` in `provider/compose.yaml` and a restart, not done. 06 shows an MCP agent at Keycloak with a registered client.

Suggestion: none for now. Revisit when Keycloak's CIMD support leaves experimental.

## C39. Step-up sends no `authorization_details` to a provider that doesn't advertise `vantage_step_up`

Example: 11 (Keycloak).

A step-up sends `authorization_details` (RFC 9396) only when the action has `details:` and the provider's discovery document lists `vantage_step_up` in `authorization_details_types_supported`, as one entry, `[{type: vantage_step_up, action, details}]`. Vantage's provider lists it. Keycloak 26.8.4 lists none and refuses any type it doesn't know ("Supported values: []"), as RFC 9396 allows, so at Keycloak the step-up goes without them. The new sign-in still has to be the same person with the asked-for `acr`, and `details:` must still hold when the action runs, but Keycloak's pages can't show what is being approved, and Keycloak can't refuse a payout on its amount. Before the fix, every step-up sent the parameter, even with no `details:`, and Keycloak refused them all (`invalid_request: Unsupported type 'payout' of authorization_details parameter`).

Tested with the fixed vantage-server: 11 passes at Keycloak, 9 tests with 2 skipped (the provider's own limit, and `mfa` in discovery), and 11/11 at `idp`, where the `sign_in` hook reads `request.authorization_details` and returns them into the ID token.

Suggestion: none; the step-up docs (`vantage-idp` examples §11) say the app sends the details only to a provider that advertises `vantage_step_up`.

## C40. The step-up address opens in any browser, and the provider URL shows the details

Example: 11.

`/api/step-up/<id>` opens in any browser, even one with no session, and sends it to the provider with the details in the URL (`authorization_details`). Only the same person's sign-in, for the original session, approves: anyone else's gets "That sign-in is someone else's; nothing was approved." But whoever holds the address sees the payout in the provider's URL. 11's README says so.

Suggestion: tie the address to the session that was refused (refuse it without that session's cookie), and push the request (PAR) so the details stay out of the URL.

## C41. Memory datasource ids count up

Example: 12 (and every `memory` datasource).

Ids a `memory` datasource makes are sequential, `"1"`, `"2"`, …, so the id of a setup row (an invite's `/setup/<id>` link) can be guessed. The code still protects it.

Suggestion: make `memory` ids random.

## C42. Keycloak user ids are global across realms

Examples: 05, 06.

A realm file can fix each user's `id`, and the examples do, so their seeds can link people ahead of time (C13). Keycloak keeps user ids unique across all realms, so importing a realm whose fixed ids another realm already has fails with a 409. The shared realm's fixed ids clashed with 05's and 06's; those realms now have ids of their own. `provider/provider.sh` prints the answer's body when an import fails.

Suggestion: none for the framework. Give each realm file its own ids.

## C43. A misleading portal error when a relay is refused

Example: 05.

When the Meter API refuses the token the portal relays, the portal logs "session field has no value and no `obtain:` script (field: "access_token")", though the session has the token. It should say that the upstream refused it.

Suggestion: report the upstream's status and reason when a relayed call is refused, and keep the `obtain:` message for a field that really is empty.
