# Concerns

What came up while making `PROVIDER=idp` and `PROVIDER=idp-mock` stand in for Keycloak. Tested with vantage-server 9d708e4 and vantage-lib 4b01bd1, built with `--all-features`. Paths to `vantage-lib/` and `vantage-server/` are in those repositories. Each concern has the example it showed up in, what happened, and a suggestion. The numbers are the ones the skipped tests name.

## C1. One port for each realm

Examples: all, mostly 07.

Keycloak serves four realms under one address, as `/realms/<name>`. A Vantage provider's routes are at the root of its listener. An `idp-mock`'s issuer is `http://<Host header>`, so it can't have a path. One vantage-server serves one API. So each realm is its own process on its own port: the mocks on 8181 to 8184, the IdPs on 8191 to 8194, and 14's realm `kiosk` on 8185 and 8195. `provider/start.sh` starts ten processes for `idp`.

Suggestion: let one vantage-server serve several `kind: idp` APIs, each under a path, with the issuer including the path, and let an `idp-mock` take a path prefix.

## C2. `*.localhost` isn't loopback

Examples: 02, 03, 07, 08 (the apps that use `<name>.localhost`).

`is_loopback_uri` in `vantage-lib/vantage-idp/src/directory.rs` accepts only `localhost`, `127.0.0.1` and `[::1]`. A mock's `RedirectRule::AnyLoopback` uses it, so `http://groups.localhost:8102/callback` is refused. The browser resolves `*.localhost` to loopback (RFC 6761). With Vantage's provider the apps run at `http://127.0.0.1:<port>` (`provider/pages.py` `app()`), so they share cookies across ports again, the thing the `*.localhost` names were there to stop. The tests run one app at a time, so they don't show it.

Suggestion: count `*.localhost` as loopback, as browsers do.

## C3. The app has no public-client mode

Examples: all.

The brief asks for clients without secrets (public, PKCE). The IdP's clients have no secret column, and a public client ignores `client_secret`. But the app's `oidc_providers` entry needs `client_secret` or `assertion_file` (`vantage-lib/vantage-spec/src/kinds/oidc.rs`). Discovery doesn't offer `client_secret_basic`, so the app sends the secret in the form body, and the IdP drops it silently. The app's login cookie key is also derived from the secret. So the examples keep `SECRET_OIDC_CLIENT`, and the comments in each `start.sh` say it's ignored.

Suggestion: a `token_auth: none` (PKCE only) mode in the RP, with a cookie key of its own. Or have the IdP refuse a secret sent to a public client instead of ignoring it.

## C4. An idp-mock's emails are always verified, and the setting is dropped silently

Example: 01 (`test_an_unverified_email_is_turned_away`, skipped on idp-mock).

The mock sets `email_verified: true` for everyone. An identity with `email_verified: false` passes the spec check, because the check's list of reserved claims (`vantage-lib/vantage-spec/src/kinds/api/idp.rs:124`, 16 names) is shorter than the engine's (`vantage-lib/vantage-idp/src/engine.rs:35`, 29 names, including `email_verified`, `roles`, `groups`, `name`). The engine then drops it without a word. With `idp`, Noor's row has `email_verified = 0`, and 01 turns her away as with Keycloak.

Suggestion: use one list in both places, so the check refuses a reserved claim. Let a mock identity set `email_verified`.

## C5. An idp-mock's people are fixed

Examples: 01 (changed email), 02 (leaving and joining groups).

A mock's identities are in its API file. Nothing changes them while it runs, and it has no admin API. Tests that change a person at the provider are skipped there. With `idp` they change the rows in `provider/idp/data/directory.db` (`pages.change_email`, `pages.set_groups`) and pass.

Suggestion: none for the mock. That's what a mock is. An admin API for the IdP's directory would let tests stop writing to SQLite.

## C6. One role per grant, never none

Example: 03 (`give_role`, skipped on idp and idp-mock).

A grant row has one `role`. A mock takes the first of an identity's `roles`, or `member`. Keycloak can give Maya `roaster` and `buyer` together. Vantage's provider can't, and Noor, who has no role at Keycloak, gets `member`. The app doesn't know `member`, so the other tests pass.

Suggestion: allow a list of roles in a grant (and on a mock identity), or several grant rows for one client and person.

## C7. `resource` and audiences

Examples: 05, 06.

An `idp-mock` has no `client_by_resource`, so any `resource` gets `error=invalid_target` ("unknown resource"), checked with curl. MCP clients such as Claude Code send `resource` (RFC 8707). So on the mock, 06's test agent leaves it out (`examples/06-mcp/tests/agent.py`) and the API takes `aud = library-agent` (`MCP_AUDIENCE`). With `idp`, the client `library` has `resource = http://127.0.0.1:8106/mcp` and a caller grant for `library-agent`, so `resource` works and `aud` is the MCP address.

05 has no audience mapper to match Keycloak's `meters`. `aud` is the client the token was made for, so `METERS_AUDIENCE` is `energy-portal`. The meters API still refuses tokens made for other apps, but it takes any token made for the portal. The fix would be for the portal to ask for `resource`, which needs a caller grant at the IdP and an `authorize_params` entry in the RP. I left it out to keep 05 the same shape on every provider.

Suggestion: let a mock accept any loopback `resource` and put it in `aud`. Document how to get a token for another API from the IdP.

## C8. No one-time code, and acr can't stand in

Example: 08 (two tests skipped on idp and idp-mock; one IdP-only test checks the safe stays shut).

Decision: on Vantage's provider, the safe stays shut, and the README says why. The IdP has no OTP, so no `amr` has `otp`. A mock sends `["mock"]`. With `idp`, `amr` comes from the upstream (`vantage-lib/vantage-idp/src/upstream.rs:856`, default `["fed"]`), here `["mock"]`. A mock's `acr_levels` are empty, so `requested_acr` is always none. On `idp`, `acr` comes only from `acr_map` or a policy, which can't see whether a second factor was used. The passkey second factor gives `["hwk", "mfa"]`, but it needs a WebAuthn harness for the tests and an issuer with a host name, not `127.0.0.1`. The app's check `contains("otp")` is also Keycloak's value. Entra and Google don't send it either.

Suggestion: let a mock identity set `amr` and `acr` (for example `amr: [pwd, otp]`), so step-up apps can be tested. Have a passkey example with a virtual authenticator.

## C9. The IdP's cookies aren't tied to a port

Examples: all with `idp` (worked round; seen in code, not reproduced).

`idp_sso` and `idp_pending` (`vantage-lib/vantage-idp/src/http.rs:1002-1012`) are set with `Path=/`, and cookies don't care about the port. An `idp` on `127.0.0.1:8191` and its upstream mock on `127.0.0.1:8181` would overwrite each other's cookies in a browser. The setup reaches the IdPs as `127.0.0.1` and their mocks as `localhost` (`provider/idp/application.yaml`), so they're on different hosts.

Suggestion: name the cookies after the issuer, or let the API set a cookie name.

## C10. No admin end-session

Example: 04.

The Keycloak tests end a session with its admin API. The IdP has no way to end a session from outside the process. `pages.end_session` uses the end-session endpoint with `id_token_hint` and no cookie. That ends the session and queues the back-channel call through the outbox, so the test passes, but it's a sign-out, not an admin act.

Suggestion: an admin route or action to end a person's sessions, which also sends back-channel logout.

## C11. An idp-mock has no back-channel logout

Example: 04 (`test_signing_out_at_the_provider_closes_the_console`, skipped on idp-mock).

The mock's clients are made up from the request and have no `backchannel_logout_uri`, so signing out at the mock never reaches the app. The spec for `idp-mock` says it stands in for a real provider. With `idp`, `front-desk` has the URI, and the test passes.

Suggestion: let a mock take a back-channel address for each client id, or call `<redirect origin>/v1/backchannel-logout` when the app asks for it.

## C12. The `keep_tokens` warning is wrong here

Example: 05.

With both providers, vantage-server logs a WARN that `keep_tokens` gets no refresh token and to add `offline_access` (`vantage-server/crates/server/src/oidc_start.rs`). The refresh token comes anyway, and renewing works (05 passes). The warning is based on the scope, not on what the provider gives.

Suggestion: warn only when a sign-in comes back without a refresh token.

## C13. Seeds linked to Keycloak accounts

Examples: 05, 06.

The customers and members were linked by Keycloak's `iss` and `sub`. Mock `sub`s are the identity keys (`maya`), and IdP `sub`s are the person ids. `seed.sh` now rewrites `iss` and `sub` for the chosen provider and writes `data/provider`. `start.sh` seeds again when it changes. Without this, 05 failed 3 of 4 tests with `KeyError: 'data'`.

Suggestion: none for the framework. Apps that link people ahead of time should say which provider the link is for.

## C14. The default link needs a verified email in the directory

Example: 01 with `idp`.

The IdP's default first sign-in links an upstream account to a directory person only when the email is verified there too. Noor's is not, on purpose, so she couldn't sign in at all, and the app never got to turn her away. `provider/idp/lib/realm.rhai` has an `on_first_sign_in` that links by email through `<realm>_person`, as Keycloak would.

Suggestion: say so in the IdP docs, and give the hook an example.

## C15. Compose project name is shared between checkouts

Examples: all with Keycloak.

`provider/compose.yaml` gets its project name from the folder, `provider`, so two checkouts of this repo use the same container. I ran Keycloak with `COMPOSE_PROJECT_NAME=architect-idp-oidc-keycloak` so as not to touch the owner's container. In one test run I forgot the variable. Compose then recreated the owner's stopped container `vantage-oidc-provider-keycloak-1`. It couldn't start, because my container had port 8180, so it is left in the state "Created". Any changes made inside the old container are gone.

Suggestion: set `name: vantage-oidc` in the compose file, or document the variable.

## C16. "Continue as" on every sign-in

Examples: all with `idp`.

A public client gets a "Continue as" page whenever the person didn't choose on the IdP's own picker. With a single upstream they never do, so every sign-in needs one more press. Keycloak goes straight back when the session is already there. The tests press it (`pages.through`).

Suggestion: skip the page when a client is first-party, or make it a client setting.

## C17. `idp::` functions reach only the provider in their own process

Example: 09 (the device desk; two tests skipped on keycloak and idp-mock).

The brief asks for a supervisor action that calls `idp::forget_device`. The functions look up the provider in a registry inside the process (`vantage-lib/vantage-idp/src/script.rs`, keyed by backend), and a `kind: idp` API can't have `actions:` or `routes:` (`vantage-lib/vantage-spec/src/kinds/api/idp.rs:20`). The provider has no HTTP route that ends a session or lists sessions either. So the floor app, a process of its own, can't forget a printer. The desk is a `kind: rest` API in the provider's project (`provider/idp/api/desk.yaml`), served by the same vantage-server as realm `vantage-oidc` with `--api vantage_oidc=127.0.0.1:8191 --api desk=127.0.0.1:8199` (`provider/start.sh`). That works because `--api a=… --api b=…` installs the `idp::` extension for the whole process. `vantage-server/crates/server/src/idp.rs` (`ScriptSlot`) notes that with IdPs on several backends, bodies reach only the first. An `idp-mock` gets no `idp::` functions at all, so there is no desk beside a mock.

Suggestion: an admin API on the provider (sessions, forget a device, end a person's sessions), taken with a `client_credentials` token, so an app in another process can do this. Or let a `kind: idp` API carry actions.

## C18. A device's offline session is named after the phone that approved it

Example: 09.

`idp::sessions` gives an offline session's `device_name`. For the device grant, that is the `User-Agent` of the browser that approved the code (`vantage-lib/vantage-idp/src/http.rs:1847`, `engine.rs:2982`), with the client id when there is none. The printer's own `User-Agent` (`label-printer/1.0`) at `/device_authorization` is not kept. So the desk shows "approved on Mozilla/5.0 (iPhone…)", and two printers one picker approved look the same apart from their times. The test checks this (`approved_on == USER_AGENT`).

Suggestion: keep the device's `User-Agent` from `/device_authorization` as the session's name, and the approver's browser beside it.

## C19. Over REST, someone the app turns away gets the same 401 as a bad token

Example: 09 (Noor's printer, Maya at the desk).

When `resolve` fails with a reason (`action/picker.yaml`: "You don't pick on this floor"), the REST answer is `401 invalid credentials`, with `WWW-Authenticate: Bearer`. The reason goes only to MCP, as a 403 (`vantage-server/crates/server/src/rest/problem.rs:49`, `rest/auth.rs:98`). A device can't tell "sign in again" from "this person may not use me". A printer that signs in again on a 401 would show code after code. `printer.py` doesn't sign in again on a 401, and the test expects the 401.

Suggestion: answer a valid token whose holder is refused with 403 and the reason on REST too, as on MCP.

## C20. An `auth: oidc` session can't read its own identity row

Example: 09.

In `action/print_label.yaml`, `session.identity(session.picker_id)` is refused: "only an action listed in `session.signed_out`, or the identity's own session, may read identity `p-21`". So is `table("picker")`. In the `resolve` action, `session.identity` "can't be called here; read the identity table instead", and `table("picker")` works there. So `picker.yaml` copies the name into a session field, `picker_name`. On the provider side, the desk's session identity is `vantage_oidc_person`, which the provider also reads, so the desk lists people through a second table file on the same SQL table (`provider/idp/table/desk_person.yaml`).

Suggestion: count the row `resolve` returned as the session's own identity, so `session.identity` works for it.

## C21. Offline sessions are lost when the provider restarts

Example: 09.

`provider/idp/datasource/memory.yaml` keeps the protocol tables in memory, and the provider refuses SQL stores for them. So the printer's sign-in survives restarts of the printer, not of the provider: after `provider/stop.sh` every printer shows a code again. The offline session is meant to last 30 days.

Suggestion: name a store in the docs that keeps offline sessions across restarts and that a demo can run without Docker, or let a single-process demo use SQLite.

## C22. A client with only local redirects is public, and can't prove itself

Example: 10 (worked round; seen in the code).

`Client::is_public` (`vantage-lib/vantage-idp/src/directory.rs:113`) makes a client public when every redirect is on 127.0.0.1, localhost or [::1]. A public client skips the proof (`engine.rs:1896`) and may not use `client_credentials` or token exchange (`engine.rs:1997`). The `proof_issuer` and `proof_subject` of such a client are ignored, and nothing says so. So a web app being tried out on this machine can't be the confidential client it will be when deployed. `expenses` (`provider/idp/seeds/seed.sql`) also lists `https://expenses.example.com/callback`, and is then a client that has to prove itself.

Suggestion: count a client with `proof_issuer` as confidential whatever its redirects, or give the clients table a `public` column. At the least, warn about a public client with a `proof_*`.

## C23. A Vantage app can't ask for these tokens

Example: 10.

The provider side is all there. The client side isn't: vantage-backend has no token exchange and no `client_credentials` with a workload assertion. An `api-client` datasource's `auth` is a bearer token, either fixed or from `oauth2_login` (an authorization-code login, `vantage-backend/src/connect/oauth2.rs`). `assertion_file` exists only for `oidc_provider`'s own code exchange (`vantage-lib/vantage-spec/src/oidc.rs:38`). So 05 relays the person's token as it is. Here, the expense app and the reconciliation are Python (`expenses/app.py`, `reconcile.py`), and only payroll is Vantage.

Suggestion: `api-client` auth types for both: `token_exchange` (subject `${session.access_token}`, a `resource`, the app's `assertion_file`) and `client_credentials` (`resource`, `assertion_file`), with the token cached until it expires.

## C24. A `resource` without a path gets a slash in `aud`

Example: 10.

With payroll's `resource` `http://127.0.0.1:8111`, and the apps asking for exactly that, the token's `aud` was `http://127.0.0.1:8111/`. Payroll's `trust: audience: http://127.0.0.1:8111` refused it ("the token's `aud` has no audience that `trust:` has"). So payroll moved to `/payroll` (`payroll/api/payroll.yaml`). The provider parses the resource as a URL (`parse_resource`), and the URL parser writes an empty path as `/`.

Suggestion: write `aud` as the client row has it, or have `trust:` compare URL audiences after the same normalisation.

## C25. Apps calling apps need the full provider

Example: 10 (`start.sh` refuses the other providers; every test skipped there).

An `idp-mock`'s clients are made up and public, so it answers `client_credentials` and token exchange with `unauthorized_client` ("client_credentials is only for clients that prove themselves", checked with curl). It also takes no `workload_issuers`. Keycloak has token exchange, but it writes no `act`, and it needs a preview feature to take a Kubernetes token as a client's proof. With client secrets instead, the example would lose both of its points: no secrets, and `act` in payroll's log.

Suggestion: let a mock take `workload_issuers` and a short `callers:` list (client, target, `delegate`), so the shape can be tried without the directory tables.

## C26. A Vantage app asks every sign-in for the same thing

Example: 11 (the payouts app is Python, `payouts/app.py`).

An `oidc_providers` entry has one fixed `authorize_params` (`vantage-lib/vantage-spec/src/oidc.rs:56`), sent with every sign-in. So a Vantage app can't sign someone in normally and then ask the provider for `max_age=0` or `acr_values=mfa` before one action. A second entry for the same provider with stronger `authorize_params` isn't allowed either: the server refuses an issuer URL written twice (`vantage-server/crates/server/src/oidc_start.rs:494`, `repeated_issuers`). The session also keeps no `acr` or `auth_time` for an action to check, unless the app's own sign-in action copies them.

Suggestion: a step-up route, such as `GET /login/{provider}?step_up=<level>&return_to=…`, that adds `max_age=0` and `acr_values`, checks `acr` and `auth_time` in the new ID token against the session's `sub`, and puts `session.acr` and `session.auth_time` where an action's `require:` can see them (`require: { acr: mfa, within: 300 }`).

## C27. Behind the idp-mock, no sign-in has an acr

Example: 11 (one test checks the refusal, on `idp` only; `STEP_UP=fresh` there).

`provider/idp/lib/realm.rhai` lists `acr_levels() { ["pwd", "mfa"] }`, and the upstream has an `acr_map` (`provider/idp/api/vantage_oidc.yaml`). But an upstream's `acr` counts only through its `acr_map` (`vantage-lib/vantage-idp/src/upstream.rs:857`), and the idp-mock never sends one: it signs in with `requested_acr`, which is none, because a mock's `acr_levels` are empty and a mock takes no `policy` (`vantage-lib/vantage-spec/src/kinds/api/idp.rs:80`). `acr` is a reserved claim, so a mock identity can't set it either. So with `acr_values=mfa`, or even `pwd`, the provider refuses the sign-in: "the sign-in at the upstream was not strong enough for this application" (`upstream.rs:969`). It is right to refuse, but the discovery document still says `acr_values_supported: ["pwd", "mfa"]`. On `idp` and `idp-mock` the app asks only for a fresh sign-in (`max_age=0`) and judges it by `auth_time`. Only the passkey second factor (needs a WebAuthn harness and a host name, not `127.0.0.1`) would give `mfa` here.

Suggestion: let a mock identity say how it signed in (`acr: mfa`, `amr: [pwd, otp]`), or give the mock's picker a "with a second factor" button that signs in with the requested acr. That would make step-up testable without Keycloak.

## C28. Switching someone off over SCIM sends the back-channel logouts late

Example: 12 (worked round in `hr/hr.py fire`, which makes one more token request).

Deactivation runs `end_all(person, "scim")` (`vantage-lib/vantage-idp/src/scim.rs:879`). That ends the SSO sessions and queues a back-channel logout for each app in the outbox (`engine.rs:4251`, `queue_backchannel`). But only `/token`, `/revoke` and `/logout` start the delivery (`IdpApi::kick_outbox`, `http.rs:726`, called at `http.rs:1684`, `1973`, `2084`), and the SCIM handler doesn't. So the rota kept Lucas signed in after he was fired: still 200 three seconds later, checked by hand. It ended 0.3 s after an unrelated, failed request to `/token`. On a quiet provider, a fired person keeps their app sessions until someone else signs in somewhere. `hr.py fire` checks the result with a new token, and that request sends the logouts.

Suggestion: kick the outbox at the end of every SCIM request that ended a session, and from any `idp::` script function that does.

## C29. SCIM needs the full provider

Example: 12 (`start.sh` refuses the other providers; every test skipped there).

An `idp-mock` takes no `scim:` ("is a `kind: idp` setting", `vantage-lib/vantage-spec/src/kinds/api/idp.rs:85`), and its people are fixed (C5), so there is nothing to provision. Keycloak serves no SCIM endpoint in the setup here. Its SCIM support is an extension, or at most a preview feature (not checked: no network), and this example doesn't add either.

Suggestion: let a mock take `scim:` with its identities as the starting directory, kept in memory, so an HR integration can be tried without the directory tables.

## C30. No SAML in the mock

Example: 13 (`start.sh` refuses `idp-mock`; every test skipped there).

`saml:` is a `kind: idp` setting (`vantage-lib/vantage-spec/src/kinds/api/idp.rs:85`), and a SAML service provider is a client row with `saml_entity_id` and `saml_acs_url`. A mock has neither. So an old SAML app can't be tried against Vantage without the directory tables. The full provider and Keycloak both pass all of 13's tests.

Suggestion: let a mock take a `saml_sps:` list (entity id → ACS URL) and answer with its identities, as it does for OIDC clients.

## C31. With `store: memory`, persistent NameIDs change at every restart

Example: 13 (seen by hand; the tests don't restart the provider).

The NameID salt is "made on the first start and kept sealed in the `key` table … never rotated" (`vantage-lib/vantage-idp/src/saml/keys.rs:290`, row `saml-nameid-salt`). With this demo's `store: memory` (`provider/idp/datasource/memory.yaml`), the `key` table goes when the provider stops. A new salt is made at the next start, and every service provider sees new NameIDs: Maya's at the wiki was `eeqiO61r…` before a restart and `UQuPVjTw…` after. A service that keys accounts by NameID would make her a second account. The provider takes no SQL store for these tables ("it needs atomic claims"), so this demo has no way to keep the salt. The signing certificate is new at each start too, so a service provider has to fetch the metadata again (`sp/app.py` reads it at its own start).

Suggestion: refuse `saml:` with `store: memory`, or warn at start that persistent NameIDs won't survive a restart. Or let the salt (and the signing keys) come from `keys_secret`, as the sealing key does.

## C32. Passkeys need an issuer on a host name, and the demo's realms are on 127.0.0.1

Example: 14 (worked round with a realm of its own, `kiosk`, at `http://localhost:8195`).

A passkey's RP id is the issuer's host, and there is no override: `passkeys:` with an IP issuer is refused at load ("need an issuer with a host name; a passkey can't be bound to an IP address", `vantage-lib/vantage-spec/src/kinds/api/idp.rs:286`, and `vantage-lib/vantage-idp/src/passkeys.rs:179`). That is right for WebAuthn, but every realm here is on 127.0.0.1, so that the provider and its idp-mock on `localhost` keep apart cookies (C9). Realm `kiosk` turns that round: the provider on `localhost`, its mock reached as 127.0.0.1 (`provider/idp/application.yaml`, `provider/pages.py` `_ON_LOCALHOST`). Any other app of the realm must then use `localhost` for the provider too, or its sign-ins don't share the provider's cookies.

Suggestion: say in the passkeys docs that a local demo needs `localhost` (or a `*.localhost` name), and that the upstream must then be on another host name.

## C33. Passkeys are the full provider's only

Example: 14 (`start.sh` refuses `idp-mock` and Keycloak; every test skipped there).

An `idp-mock` takes no `passkeys:` (`vantage-lib/vantage-spec/src/kinds/api/idp.rs:83` lists it among the `kind: idp` settings), and its people only pick themselves from a list. Keycloak has passkeys (WebAuthn passwordless), but the brief's Keycloak list for these examples is device grant, token exchange, step-up and SAML, so no Keycloak realm for 14 was made. The `kiosk` realm has no Keycloak counterpart.

Suggestion: none for the mock; a passkey there would prove nothing about the person. Keycloak's passwordless flow could be a follow-up example.

## C34. With `store: memory`, every passkey is gone at a restart

Example: 14 (seen by hand: Dana 1 and Aiko 3 passkeys before `provider/stop.sh` and `start.sh idp`, none after; the tests restart nothing).

Passkeys are `Role::Credential` rows in the provider's store (`vantage-lib/vantage-idp/src/passkeys.rs:377`), and so are the enrolment links. With this demo's `store: memory` (`provider/idp/datasource/memory.yaml`), a restart takes them all, without a word: staff whose passkey is gone get "That didn't work.", as for a broken one, and need a new link. The softlock counters go too, which is the only way this demo has to end a lock early. As in C31, the store can't be SQL here.

Suggestion: warn at start when `passkeys:` runs on `store: memory`, or refuse it outside a `local` profile.

## C35. `idp::sessions` and `idp::forget_device` need a client filter

Example: 09 (`provider/idp/action/printers.yaml` and `forget_printer.yaml`).

`idp::sessions(person)` lists one person's sessions, so the desk finds the printers' sessions by looping over every person (`for person in table("desk_person").list()`) and every session of each, keeping those of client `label-printer`. `forget_printer` loops the same way to check that the id is a printer's before `idp::forget_device` ends it. Both are O(people) store reads per request.

Suggestion: let `idp::sessions` take a client filter (all sessions of one client, across people), and let `idp::forget_device` take the client the session must belong to.

## C36. The full provider's metadata-document clients can't be tried on one machine

Example: 15 (the whole sign-in runs at the idp-mock only; at `idp` the tests show the refusals).

`mcp_clients.allow` takes only exact `https://` URLs (`vantage-lib/vantage-spec/src/kinds/api/idp.rs:270`), and the provider fetches them with reqwest, whose TLS here is native-tls (`default-tls`, checked with `cargo tree -e features`): the system's trust store. A local agent's document over https needs a certificate this machine trusts, so a CA in the macOS keychain, which this demo can't add. The one way round, `MetadataClients::allow_http_loopback`, is for the crate's tests: "No config reaches it" (`vantage-lib/vantage-idp/src/metadata.rs:93`). So the provider refuses Night Owl's `http://127.0.0.1:8119/client.json` without a request, and for the listed `https://localhost:8119/client.json` it connects, gets no TLS answer from the agent's http listener, and refuses that too: `invalid_client`, "unknown or inactive client" both times, with nothing in the provider's log to say which. PAR, `resource` and the "tokens only for a `resource`" rule for such clients are untested here at `idp`; 06 shows `resource` with a registered agent.

Suggestion: let a `local` profile take loopback `http://` URLs on `mcp_clients.allow`, as the tests' switch does, or take a CA file for document fetches. Log `client_metadata_refused` with its reason by default.

## C37. At an idp-mock, an MCP server takes tokens for one agent at a time

Example: 15 (`start.sh` sets `MCP_AUDIENCE` to Night Owl's document URL for `idp-mock`).

The mock refuses `resource` (C7), so a metadata-document client's access token has `aud` = its client id, the document's URL (`"aud": "http://127.0.0.1:8119/client.json"`, read from a token). An MCP server that wants tokens made for it can't name itself, so it has to list each agent by its URL. That undoes "any agent": a second agent, at another port, is refused by the desk until it is added. The full provider makes the token for the server's address, as 06 shows.

Suggestion: let the mock take `resource` for any loopback URL and put it in `aud`, as it takes any loopback document.

## C38. No metadata-document clients at Keycloak here

Example: 15 (`start.sh` refuses Keycloak; every test skipped there).

The brief's Keycloak list for these examples is device grant, token exchange, step-up and SAML. Whether this Keycloak can take a client metadata document was not checked (no network), and its realm in `provider/realm/` has no such setting. 06 shows an MCP agent at Keycloak with a registered client.

Suggestion: none for now. Revisit when Keycloak documents CIMD support.
