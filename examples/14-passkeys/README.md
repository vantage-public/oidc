# Passkeys

The night shift clocks in on a shared kiosk by the staff door. Nobody types a name or a password there: they press Clock in, hold up their phone, and the kiosk says "Aiko Tanaka clocked in at 23:02". The phone's passkey says who they are. Dana, the night manager, gives each new person a one-time link to make their passkey on, and takes a lost phone's passkeys away.

The kiosk is a small Python program (`kiosk/app.py`). The night desk it calls for Dana is a Vantage API beside the provider, over the provider's own tables.

## Run it

You need a Python with `httpx`, and an Enterprise `vantage-server` for the provider. Only Vantage's own provider runs this example: see [Provider](#provider).

```sh
PROVIDER=idp IDP_SERVER=/path/to/enterprise/vantage-server PYTHON=/path/to/python ./start.sh
```

It starts the provider, `idp/`, at http://localhost:8214 with its night desk at http://127.0.0.1:8414/desk, and the kiosk at http://127.0.0.1:8114.

## Try it

- Open http://127.0.0.1:8114/manager and sign in as `dana` with `demo`. Her page lists the staff and how many passkeys each has.
- Type `aiko` and press Enrolment link. The answer has a link `http://localhost:8214/setup/<id>?code=…`. Open it in a private window, or on a phone that reaches this machine as `localhost`: a browser with a passkey store (or a security key) makes one. Opening it again says the link is unknown or used.
- Open http://127.0.0.1:8114 in that window, press Clock in, then Sign in with a passkey. Pick nothing: the browser offers Aiko's passkey for `localhost`. The kiosk says she clocked in.
- Press Clock in again and sign in as `dana` with her password instead: the kiosk says it takes passkeys only.
- On Dana's page, type `aiko` and press Lost phone: her passkeys are gone, and the next clock-in with them says "That didn't work."

## How it's built

**The provider** (`idp/api/idp.yaml`). WebAuthn binds a passkey to a host name, and the provider refuses a passkey method on an IP issuer, so its issuer is `http://localhost:8214` (`IDP_ISSUER` in `start.sh`):

```yaml
kind: idp
idp:
  tables: { people: person, methods: auth_method }
  apps:
    kiosk:
      client_secret: "${secret.oidc_client}"
      redirect_uris: [http://127.0.0.1:8114/callback, http://localhost:8114/callback]
      audience: [desk]
  methods:
    password: { type: password }
    passkey: { type: passkey, rp_name: Night shift kiosk }
  hook:
    claims: |
      #{ roles: if person.manager == true { ["manager"] } else { [] } }
```

Its sign-in page then offers "Sign in with a passkey" beside the password form. The options name no credential, so the phone offers whatever passkey it holds for `localhost`, and the user handle in the answer says whose it is. The sign-in's `amr` is `["hwk", "user"]`. Dana, the night manager, also has a password (`idp/seeds/auth_method.yaml`); the others have no way in until they make a passkey. The `claims` hook gives her the role `manager`, which the kiosk's manager page checks.

**Passkeys are rows.** Each passkey is a row of `auth_method` (`kind: passkey`, `subject` the credential id, `secret` the sealed credential, which no API ever reads). An enrolment link is a pending row: no `subject` yet, the link's code as its `secret` (stored as its hash) and its life as `expires_at`. `idp/action/enrolment_link.yaml` inserts one:

```rhai
let code = random::token(24);
let id = table("auth_method").insert(#{ person: args.person, kind: "passkey", secret: code,
  enabled: true, created_at: now().unix, expires_at: (now() + duration("24h")).unix });
#{ name: who.name, link: `/setup/${id}?code=${code}` }
```

`{issuer}/setup/<id>?code=` registers a passkey for that row's person from any browser, replaces the code with the credential and clears `expires_at`. It signs no one in. Whoever opens it first gets the passkey, so it goes to the person alone.

**The night desk** (`idp/api/desk.yaml`) is a `kind: rest` API of the provider's project, served by the same vantage-server. `staff` lists people, `passkeys` lists and deletes `auth_method` rows (`?kind=passkey&person=aiko`: `filter` says which columns a client may filter on), and `POST /enrolment_link` runs the action. It takes the provider's own access tokens made for `desk` (`trust: [{ issuer: self, audience: desk }]`), whose `sub` is the person's row id. Who sees what is the tables' own rule (`idp/table/auth_method.yaml`, `idp/table/person.yaml`):

```yaml
invariants:
  person:
    script: |
      table.where("kind", "passkey");
      if !session.manager { table.where("person", session.person_id); }
```

with the session's `manager` and `person_id` from `idp/application.yaml`. The desk sees passkey rows only, whatever a caller filters on, so Dana's password row stays out of it. Dana sees and removes every row and makes links for anyone; anyone else sees their own rows and makes links only for themselves. Deleting a passkey row ends the sessions it signed in.

**The kiosk.** `/clock-in` sends the browser to the provider with `prompt=login`, so the last person's session isn't the next one's, and PKCE, `state` and `nonce`. On the way back it checks the state against a short-lived cookie (`secrets.compare_digest`), trades the code with its client secret, and checks the ID token's issuer, audience and nonce. A clock-in counts only when `amr` has `hwk` and `auth_time` is from this sign-in. It keeps no session for staff. `/manager` signs Dana in the same way, keeps her access token in a session (8 hours at most, 30 minutes unused) and calls the desk with it. Lost phone lists the person's passkey rows at the desk and deletes each.

## What the framework does

- The ceremonies: options, challenge, and the checks on the answer (origin, RP id, user verification, signature), with webauthn-rs. Only discoverable passkeys are taken, so sign-in needs no name.
- Enrolment links: a pending row completed at `/setup/<id>?code=`, once, before its `expires_at`, in one claim.
- Clone detection: a passkey whose counter goes back is refused, switched off, and its sessions end. The real phone is refused from then on too, as the provider can't tell which is which.
- Softlock: 5 failed passkeys in 15 minutes lock passkey sign-in for 15 minutes, for that person and for the address it came from. The answer to any failure is only "That didn't work."
- The desk: rows under the tables' own rules, and the `secret` column never selected, filtered on or written by it.
- The page script, under a per-response CSP nonce.

The standards: [WebAuthn Level 2](https://www.w3.org/TR/webauthn-2/), and the `amr` values of [RFC 8176](https://www.rfc-editor.org/rfc/rfc8176).

## What stays yours

Who may make links (the tables' rules), how a link reaches the person (here Dana reads it out or messages it), what a clock-in records, and that the kiosk takes passkeys only (`clocked_in` in `kiosk/app.py`).

## Good to know

- The kiosk is one address, so the softlock's address lock is the whole kiosk: five failed passkeys there lock everyone out of passkey sign-in for 15 minutes. A failure counts only once the passkey is one the provider has, so a stranger can't do that with made-up ones.
- The provider keeps everything in memory here (`idp/datasource/memory.yaml`): every passkey, link and lock is gone when it restarts, and staff need new links. On a `surreal-db` datasource they last.
- A clone switches the passkey off for good. Dana removes it and makes a new link.
- Use `localhost`, not 127.0.0.1, for the provider: a passkey for `localhost` isn't offered at 127.0.0.1.
- Clock-ins are kept in the kiosk's memory, for the demo.

## Before you deploy

- Serve the provider on https under its real name. Passkeys made for `localhost` don't move to it.
- Keep the provider's tables on a `surreal-db` datasource.
- Send links by a channel the person controls, and make them only after checking who asks.
- Behind a proxy, set the provider's `trust_forwarded` so it sees each client's own address. Otherwise the proxy is the one address, and the address lock covers everyone.
- Set `SECRET_OIDC_CLIENT` from your secret store, and keep the kiosk's sessions and clock-ins somewhere other than memory.

## Provider

Only `PROVIDER=idp`: there is no `keycloak/realm.json`, so `start.sh` refuses Keycloak and the tests skip there (C33).

Keycloak 26.8.4 (the one in `../../provider/compose.yaml`) takes this example's software authenticator: checked with a throwaway realm, a `webauthn-register-passwordless` registration and a passkey sign-in with no name both passed. What keeps 14 off Keycloak is the rest of it: Keycloak sends enrolment links ("execute actions") only by email, and this setup has no mail server; its ID token has no `amr` without extra mappers; and the night desk would be its admin API, with admin roles for Dana.

## Tests

With the kiosk running, set up as in [01](../01-sign-in/README.md#tests) with `cryptography` as well, run `PROVIDER=idp pytest tests`. The phone is software (`tests/authenticator.py`): it makes P-256 passkeys and answers the provider's options as a browser's `navigator.credentials` would.

The last test locks passkey sign-in from this machine for 15 minutes. To run the tests again sooner, restart `./start.sh`; the tests say so if it is still locked.

## Reset

Restart `./start.sh`: passkeys, links and locks are in the provider's memory, and clock-ins and sessions in the kiosk's.
