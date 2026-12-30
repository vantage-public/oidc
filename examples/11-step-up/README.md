# Step-up

Priya works in finance. She signs in to the payouts app in the morning and approves what is waiting. A payout of 4,200 goes through with the sign-in she has. One of 18,500 doesn't: the app sends her back to the provider, which must sign her in again, and at Keycloak asks for the code from her phone. Only then is that one payout approved. The next big one asks again. Someone without a grant for payouts sees none of them.

The app is a small Python program, because a Vantage app sends the same parameters with every sign-in and can't ask for more before one action (CONCERNS.md C26).

## Run it

You need a Python with `httpx`.

```sh
PYTHON=/path/to/python ./start.sh                   # Keycloak
PROVIDER=idp PYTHON=/path/to/python ./start.sh      # or idp-mock
```

It starts the provider (Keycloak in Docker, or `../../provider/start.sh`) and the app at http://127.0.0.1:8112.

## Try it

- Open http://127.0.0.1:8112 and sign in as `priya` (password `demo` at Keycloak). There are six payouts.
- Approve Bean Brothers (4,200): done.
- Approve Roastworks GmbH (18,500). At Keycloak you get a page for a code, with `priya` filled in. Her "phone" is `phone_code()` in `tests/browser.py`: `$PYTHON -c 'import sys; sys.path[:0] = ["tests"]; import browser; print(browser.phone_code())'`. At the Vantage provider you pick Priya again. Back at the app, the payout is approved.
- Approve Harbour Freight (26,000): it asks again.
- Sign in as `maya`: "you have no grant for payouts".

## How it's built

**Asking for more.** A normal sign-in is the code flow with PKCE. When Priya approves a payout over 10,000, `payouts/app.py` starts one more sign-in, for that payout only, with two more parameters:

```
max_age=0          sign her in now, whatever session the provider has
acr_values=mfa     with a second factor (STEP_UP=mfa, at Keycloak)
```

At the callback the app takes the new ID token only if it is Priya's again (`sub`), its `auth_time` is no earlier than when the step-up started, and, with `STEP_UP=mfa`, its `acr` is `mfa`. Its `roles` replace the session's, and must still have `finance`: a grant taken away since the morning counts. Then it approves that one payout. The step-up isn't kept: the next big payout asks again.

**Keycloak.** The `payouts` client (`provider/realm/vantage-oidc.json`) has a browser flow of its own, `payouts: a code for big payouts`, with two levels:

| level | `acr` | asks | for how long |
|---|---|---|---|
| 1 | `pwd` | the password | 10 hours (`loa-max-age`) |
| 2 | `mfa` | the code (`auth-otp-form`) | every time (`loa-max-age: 0`) |

`acr.loa.map` names the levels `pwd` and `mfa`. So `acr_values=mfa` gets the code page and an ID token with `acr: mfa` and a new `auth_time`. Priya has a TOTP credential, and only this client uses the flow, so nobody else is asked for a code.

**Vantage's provider.** `provider/idp/lib/realm.rhai` lists the levels, weakest first, and the upstream's `acr_map` says what the upstream's `acr` counts as (`provider/idp/api/vantage_oidc.yaml`):

```rhai
fn acr_levels() { ["pwd", "mfa"] }
```

```yaml
upstreams:
  - { provider: vantage_oidc, acr_map: { mfa: mfa, pwd: pwd } }
```

The upstream here is the idp-mock, which sends no `acr`, so no sign-in through it is `mfa` and the provider refuses `acr_values=mfa` (C27). So on `idp` and `idp-mock`, `start.sh` sets `STEP_UP=fresh`: the app asks only for `max_age=0` and judges the step-up by `auth_time`. The provider takes `max_age=0` as it should: it sends Priya back to the upstream and checks that the upstream's `auth_time` is newer than the request.

`grant` rows say who sees payouts: Priya has the role `finance` in `payouts` (`provider/idp/seeds/seed.sql`). At Keycloak it is the client role `finance`, and at the idp-mock her `roles`.

## What the framework does

- Keycloak and Vantage's provider sign the person in again for `max_age=0`, even with a session, and put the new `auth_time` in the ID token.
- Keycloak asks for the code only when `acr_values` asks for level 2, and writes `acr: mfa`.
- Vantage's provider lists `acr_values_supported` from `acr_levels()`, takes an upstream's `acr` only through its `acr_map`, and refuses a sign-in weaker than the `acr_values` asked for. It doesn't pass it on with a weaker `acr`.
- Each sign-in's `state` is tied to the browser that started it (an HttpOnly cookie, compared with `secrets.compare_digest`), and a sign-in not finished within 10 minutes is forgotten. That is the app's code, `payouts/app.py`.

## What stays yours

The limit (10,000), what counts as strong enough (`strong_enough` in `payouts/app.py`), that a step-up is for one payout and kept for none after it, and who has a grant.

## Good to know

- At Keycloak the step-up asks only for the code. Her password is still good for level 1. A code is taken once: a second step-up in the same 30 seconds needs the next code.
- `max_age=0` with Keycloak's flow gives a new `auth_time` after the code alone, so the app's freshness check passes there too.
- At the Vantage provider, someone else can be picked during the step-up. The provider signs them in, and the app refuses the result: "That sign-in was someone else's". At Keycloak the code page has only Priya's name on it.
- A session lasts 8 hours at most, and 30 minutes unused.
- The approvals are kept in memory. A restart puts the six payouts back.

## Before you deploy

- Check the ID token's signature in the app. The demo reads it without checking, because it came straight from the token endpoint.
- Give the app a real client secret (`CLIENT_SECRET`), and serve it over https with `Secure` cookies.
- Keep the payouts and the approvals in a database, with who approved what and the `acr` and `auth_time` of the step-up.
- For Vantage's provider, use an upstream that sends `acr` (Keycloak's realm sends `mfa` after its code), map it with `acr_map`, and set `STEP_UP=mfa`. Or turn on passkeys as the second factor.

## Provider

| test | keycloak | idp | idp-mock |
|---|---|---|---|
| only someone with a grant sees the payouts | ✓ | ✓ | ✓ |
| a small payout needs only the sign-in she has | ✓ | ✓ | ✓ |
| a big payout needs a new sign-in | ✓ code | ✓ pick | ✓ pick |
| a wrong code approves nothing | ✓ | skip (C8, C27) | skip (C8, C27) |
| a grant taken away before the step-up approves nothing | ✓ | ✓ | skip (C5) |
| someone else signing in approves nothing | ✓ | ✓ | ✓ |
| a step-up finishes only in the browser that started it | ✓ | ✓ | ✓ |
| the provider refuses `mfa` its upstream can't vouch for | skip (C27) | ✓ | skip (C27) |

## Tests

With the app running, set up as in [01](../01-sign-in/README.md#tests), run `pytest tests` with the same `PROVIDER`. They approve one small and one big payout each run, so restart the app after two runs.

## Reset

Restart the app.
