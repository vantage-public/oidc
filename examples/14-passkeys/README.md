# Passkeys

The night shift clocks in on a shared kiosk by the staff door. Nobody types a name or a password there: they press Clock in, hold up their phone, and the kiosk says "Aiko Tanaka clocked in at 23:02". The phone's passkey says who they are. Dana, the night manager, gives each new person a one-time link to make their passkey on, and takes a lost phone's passkeys away.

The kiosk is a small Python program (`kiosk/app.py`). The night desk it calls for Dana is a Vantage API beside the provider.

## Run it

You need a Python with `httpx`, and Vantage's full provider: passkeys are only there (C33).

```sh
PROVIDER=idp PYTHON=/path/to/python ./start.sh
```

It starts the provider, with realm `kiosk` at http://localhost:8195 and its night desk at http://127.0.0.1:8196, and the kiosk at http://127.0.0.1:8117.

## Try it

- Open http://127.0.0.1:8117/manager and sign in as `dana` (through the realm's idp-mock). Her page lists the staff and how many passkeys each has.
- Type `aiko` and press Enrolment link. The answer has a link `http://localhost:8195/passkeys/enrol/…`. Open it in a private window, or on a phone that reaches this machine as `localhost`: a browser with a passkey store (or a security key) makes one. Opening it again says the link is used up.
- Open http://127.0.0.1:8117 in that window, press Clock in, then Sign in with a passkey. Pick nothing: the browser offers Aiko's passkey for `localhost`. The kiosk says she clocked in.
- Press Clock in again and choose `kiosk` instead (the idp-mock): the kiosk says it takes passkeys only.
- On Dana's page, type `aiko` and press Lost phone: her passkeys are gone, and the next clock-in with them says "That didn't work."

## How it's built

**The realm.** WebAuthn binds a passkey to a host name, and the provider refuses `passkeys:` on an IP issuer (C32). The other realms here are on 127.0.0.1, so 14 has one of its own, `kiosk`, on `localhost`. Its upstream idp-mock is reached as 127.0.0.1 the other way round, so their cookies stay apart (`provider/idp/application.yaml`). People, the `kiosk` client and grants are rows in `provider/idp/seeds/seed.sql`: Dana has `manager`, everyone else is a `member`.

**Passkeys.** `provider/idp/api/kiosk.yaml` has:

```yaml
passkeys:
  use: sign_in            # a passkey is a way to sign in, without a name
  rp_name: Night shift kiosk
```

The provider's "Choose how to sign in" page then offers "Sign in with a passkey" beside the upstream. Its options name no credential (`allowCredentials` is empty), so the phone offers whatever passkey it holds for `localhost`, and the user handle in the answer says whose it is. The sign-in's `amr` is `["hwk", "user"]`.

`passkeys.first` is `link` (the default): the only way to a first passkey is a link an admin makes with `idp::passkey_link(person)`. It is good for 24 hours and once. It signs no one in; opening it in a browser that has never signed in is enough.

**The night desk.** `provider/idp/api/kiosk_desk.yaml` is a REST API in the same vantage-server as the realm, because `idp::passkey_link`, `idp::passkeys` and `idp::remove_passkey` reach only the provider of their own process (C17). It takes access tokens made for `kiosk`, and `action/night_manager.yaml` lets in only someone with the role `manager`. `GET /staff` lists people and their passkeys (name, and whether one is switched off), `POST /enrolment_link` makes a link, `POST /remove_passkeys` removes every passkey of a person.

**The kiosk.** `/clock-in` sends the browser to the provider with `prompt=login`, so the last person's session isn't the next one's, and PKCE, `state` and `nonce`. On the way back it checks the state against a short-lived cookie (`secrets.compare_digest`), then the ID token's issuer, audience and nonce. A clock-in counts only when `amr` has `hwk` and `auth_time` is from this sign-in. It keeps no session for staff. `/manager` signs Dana in the same way, keeps her access token in a session (8 hours at most, 30 minutes unused) and calls the desk with it.

## What the framework does

- The ceremonies: options, challenge, and the checks on the answer (origin, RP id, user verification, signature), with webauthn-rs.
- Takes only discoverable passkeys for `use: sign_in`.
- Enrolment links: random, stored as a hash, 24 hours, single use, used up when the passkey is saved.
- Clone detection: a passkey whose counter goes back is refused, switched off, and its sessions end. The real phone is refused from then on too, as the provider can't tell which is which.
- Softlock: 5 failed passkeys in 15 minutes lock passkey sign-in for 15 minutes, for that person and for the address it came from. The answer to any failure is only "That didn't work."
- The page script, under a per-response CSP nonce.

The standards: [WebAuthn Level 2](https://www.w3.org/TR/webauthn-2/), and the `amr` values of [RFC 8176](https://www.rfc-editor.org/rfc/rfc8176).

## What stays yours

Who may make links (`action/night_manager.yaml`), how a link reaches the person (here Dana reads it out or messages it), what a clock-in records, and that the kiosk takes passkeys only (`clocked_in` in `kiosk/app.py`).

## Good to know

- The kiosk is one address, so the softlock's address lock is the whole kiosk: five failed passkeys there lock everyone out of passkey sign-in for 15 minutes. A failure counts only once the passkey is one the provider has, so a stranger can't do that with made-up ones.
- With `store: memory`, every passkey and link is gone when the provider restarts (C34). Staff then need new links.
- A clone switches the passkey off for good. Dana removes it and makes a new link.
- Use `localhost`, not 127.0.0.1, for the provider: a passkey for `localhost` isn't offered at 127.0.0.1.
- Clock-ins are kept in the kiosk's memory, for the demo.

## Before you deploy

- Serve the provider on https under its real name. Passkeys made for `localhost` don't move to it.
- Keep the provider's tables in a store that survives restarts (C34).
- Send links by a channel the person controls, and make them only after checking who asks.
- Behind a proxy, set vantage-server's forwarded-header rules so the provider sees each client's own address. Otherwise the proxy is the one address, and the address lock covers everyone.
- Keep the kiosk's sessions and clock-ins somewhere other than memory.

## Provider

| test | idp | idp-mock | keycloak |
|---|---|---|---|
| all 7 | ✓ | skip (C33) | skip (C33) |

`start.sh` refuses `idp-mock` and Keycloak.

## Tests

With the kiosk running, set up as in [01](../01-sign-in/README.md#tests) with `cryptography` as well, run `PROVIDER=idp pytest tests`. The phone is software (`tests/authenticator.py`): it makes P-256 passkeys and answers the provider's options as a browser's `navigator.credentials` would.

The last test locks passkey sign-in from this machine for 15 minutes. To run the tests again sooner, restart the provider (`../../provider/stop.sh`, then `./start.sh`); the tests say so if it is still locked.

## Reset

Restart the provider: passkeys, links and locks are in its memory. Restart the kiosk for its clock-ins and sessions.
