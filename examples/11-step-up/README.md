# Step-up

Priya works in finance. She signs in to the payouts app in the morning and approves what is waiting. A payout of 4,200 goes through with the sign-in she has. One of 18,500 doesn't: the app sends her back to the provider, which signs her in again, fresh, and asks for the code from her phone. That sign-in approves that one payout, as it was when she approved it, once. The next big one asks again. Someone without `finance` sees none of them.

There is no sign-in script and no code of the app's own: `step_up:` on the action asks for the new sign-in, and Vantage checks what comes back.

## Run it

As in [01](../01-sign-in/README.md):

```sh
./start.sh
```

It imports this example's realm, `keycloak/realm.json`, the first time. The app is at http://localhost:8111.

## Try it

The accounts are `priya`, `omar` (both in finance) and `maya`, password `demo`.

- Open http://localhost:8111 and sign in as `priya`. There are six payouts.
- Approve Bean Brothers (4,200): done, "Approved".
- Approve Roastworks GmbH (18,500). The provider asks for the code (at `idp`, for the password again first). Her "phone" is `phone_code()` in `tests/browser.py`: `python -c 'import sys; sys.path[:0] = ["tests"]; import browser; print(browser.phone_code())'`. Back at the app, the page runs the approval again, and it goes through: "Approved, with the code".
- Approve Harbour Freight (26,000). At `idp`, the provider itself says no after the code: "Payouts over 20,000 need two approvers."
- Sign in as `maya`: "You have no grant for payouts."

## How it's built

The action says when it needs more, and what:

```yaml
# action/approve.yaml
kind: script
label: Approve
table: payout
step_up:
  when: row.amount > 10000         # default: every run
  acr: mfa                         # sent as acr_values; the new ID token's acr must be it
  details: |                       # sent as RFC 9396 authorization_details; must still hold
    #{ type: "payout", payee: row.payee, amount: row.amount, currency: "EUR" }
body: |
  if row.approved_at != () { fail("This payout is approved already."); }
  let acr = if step_up == () { "pwd" } else { step_up.acr };
  table("payout").patch(row.id, #{ approved_by: session.person_id, approved_at: now(), approved_acr: acr });
  #{ approved_by: session.person_id, approved_acr: acr }
```

`api/public.yaml` serves it as `POST /api/payouts/{id}/approve`, with `session: { login: true }`: a step-up needs a browser sign-in on the API.

- **The refusal.** A run over 10,000 with no approval waiting is a 403: `{"type": "step_up_needed", "detail": "step-up needed: sign in again to approve this", "sign_in": "/api/step-up/<id>"}`. On the WebSocket it is the run's error, with `code: "step_up_needed"`.
- **The new sign-in.** `web/index.html` opens `sign_in` with `?return_to=/`. Vantage sends the browser to the provider with `max_age=0`, `acr_values=mfa` and `login_hint` (her email, a session field). If the provider's discovery lists `vantage_step_up` in `authorization_details_types_supported`, as `idp` does, the payout goes too, as RFC 9396 `authorization_details`: `[{"type": "vantage_step_up", "action": "approve", "details": {"type": "payout", "payee": …, "amount": 18500, "currency": "EUR"}}]`. Keycloak lists no types and refuses ones it doesn't know, so it gets none, and its pages can't show what is being approved.
- **The check.** At the callback, the new ID token must be the same person, signed in after the step-up started, with `acr` `mfa`; when the payout was sent as `authorization_details`, the token must carry them, exactly (a token without them approves nothing: "The provider approved something else; nothing was approved."). Otherwise nothing is approved: "That sign-in is someone else's; nothing was approved." Her session doesn't change.
- **The approval** is kept in memory for 5 minutes, for her session, this action and this payout. The page runs the action again, and that run takes it. It is used once. If the payout changed in between (its `details` differ), the run fails with "This changed after you approved it. Approve it again." and the approval is gone.

Who sees the payouts is a rule on the table, from the provider's `roles` claim, which the session keeps (`roles: { list: true, from: proof.roles }` in `application.yaml`):

```yaml
# table/payout.yaml
invariants:
  id:
    script: if !session.roles.contains("finance") { fail("You have no grant for payouts."); }
```

A person is made at their first sign-in, with a row in `table/auth_method.yaml` for their account at the provider, as in [01](../01-sign-in/README.md).

**Keycloak.** The `payouts` client in `keycloak/realm.json` has a browser flow of its own, `payouts: a code for big payouts`, with two levels:

| level | `acr` | asks | for how long |
|---|---|---|---|
| 1 | `pwd` | the password | 10 hours (`loa-max-age`) |
| 2 | `mfa` | the code (`auth-otp-form`) | every time (`loa-max-age: 0`) |

`acr.loa.map` on the client names the levels `pwd` and `mfa`, and a client-role mapper puts `finance` in the `roles` claim.

On a step-up Keycloak keeps who she is and asks only for her code, with "Restart login" beside her name for anyone else. It gets no `authorization_details`, so it can't refuse a payout on its amount; the app still approves only that payout, as it was.

## Good to know

- `when:` and `details:` run on a small engine of their own: arithmetic, comparisons and text over `row`, `args` and `session`. `amount` is an `int` of euros, because `when` refuses to compare a number with text.
- A `when` that throws asks for the step-up. A typo asks every time, not never.
- The approvals are in the app's memory: a restart forgets them, and two replicas need sticky sessions.
- A step-up runs only through an API. The desktop app and another action's `actions.approve()` are refused.
- The sign-in address opens in any browser, but only Priya's own sign-in there approves, and only for her session. Anyone holding the address sees the payout in the provider's URL.
- Approving on the phone instead (CIBA, `via: phone`) isn't available yet: it fails the load.
- Each code works once, and 5 wrong codes in 15 minutes lock Priya out at `idp` (10 at Keycloak).

## Before you deploy

As in [01](../01-sign-in/README.md#before-you-deploy), with these differences:

- The redirect address is `https://<your host>/api/callback`.
- Remove the seeded phones, `m-priya-otp` and `m-omar-otp` in `idp/seeds/auth_method.yaml`, and the OTP credentials in `keycloak/realm.json`.
- If you deploy `idp/` too, leave out `idp/api/admin.yaml`: it is a test fixture, and its published token lets anyone read who has `finance`.
- Run one replica, or route each session to the same one: the approvals are in its memory.

## Provider

`./start.sh` uses Keycloak. To use Vantage's own identity provider instead:

```sh
PROVIDER=idp IDP_SERVER=/path/to/enterprise/vantage-server ./start.sh
```

It serves this example's provider, `idp/`, at http://127.0.0.1:8211, with its admin desk at http://127.0.0.1:8311/admin. `idp/api/idp.yaml`:

```yaml
kind: idp
idp:
  tables: { people: person, methods: auth_method }
  acr_values_supported: [pwd, mfa]
  apps:
    payouts:
      client_secret: "${secret.oidc_client}"
      redirect_uris: [http://127.0.0.1:8111/api/callback, http://localhost:8111/api/callback]
  methods:
    password: { type: password }
    otp: { type: otp }
  hook:
    sign_in: |
      let step_up = request.acr_values.contains("mfa");
      let d = request.authorization_details ?? [];
      let approving = false;
      for x in d {
        if x.type == "vantage_step_up" && x.action == "approve" {
          approving = true;
          if x.details.amount > 20000 { throw "Payouts over 20,000 need two approvers."; }
        }
      }
      if step_up && !approving { throw "This sign-in doesn't say what it approves. Start again from the app."; }
      if step_up && !methods.contains("otp") { require("otp"); }
      #{ authorization_details: request.authorization_details }
    claims: |
      #{ acr: if methods.contains("otp") { "mfa" } else { "pwd" }, roles: person.roles }
```

- A normal sign-in is the password. `acr_values=mfa` adds the code (`require("otp")`).
- This provider lists `vantage_step_up` in its discovery, so the app sends the payout. The `sign_in` hook reads it from `request.authorization_details` (the action's key is `action`, what its `details:` made is `details`, with its own `type: "payout"` inside), refuses over 20,000, and returns them, which puts them in the ID token for the app to check. Without that return they stay out of the token; return a filtered list to keep less.
- Refuse on them in `sign_in`: the `allow` hook doesn't see them.
- A step-up (`acr_values=mfa`) whose request has no `vantage_step_up` entry for `approve` is refused before the code is asked for: the details were taken off the sign-in address, and the 20,000 limit would not see the payout. The app refuses such a sign-in too.
- `acr` comes from the `claims` hook: what she did, not what was asked.
- Priya and Omar have phones (sealed `otp` rows, as in [08](../08-one-time-code/README.md#provider)); Maya has a password only and no roles.
- The provider keeps everything in memory and starts from the seeds each time, so a restart forgets used codes and locks.

| test | keycloak | idp |
|---|---|---|
| only finance sees the payouts | ✓ | ✓ |
| a small payout needs only the sign-in she has | ✓ | ✓ |
| a big payout asks for a fresh sign-in with the code, for that payout | ✓ (no `authorization_details`) | ✓ |
| a big payout is approved after the step-up, once | ✓ | ✓ |
| a payout changed after the approval needs a new one | ✓ | ✓ |
| a wrong code approves nothing | ✓ | ✓ |
| someone else signing in approves nothing | ✓ ("Restart login" first) | ✓ |
| only her sign-in approves on her address | ✓ | ✓ |
| the provider refuses a payout over its own limit | skip (gets no `authorization_details`) | ✓ |
| a sign-in finishes only in the browser that started it | ✓ | ✓ |
| the provider lists `mfa` | skip (Keycloak lists `0`, `1`) | ✓ |

A person is made at their first sign-in at either provider: after switching providers, run `./seed.sh` with the app stopped.

## Tests

With the app running, set up as in [01](../01-sign-in/README.md#tests), run `pytest tests` with the same `PROVIDER` as the app. Each test puts the payouts back first. The provider takes each code once, so a run may wait up to 30 seconds for the next code.

## Reset

Restart the app to forget approvals; restart with `PROVIDER=idp` to forget used codes and locks too. With the app stopped, rebuild the database with `./seed.sh`. To forget changes made in Keycloak (every example's realm), run `docker compose -f ../../provider/compose.yaml down`, then `./seed.sh` again: Keycloak gives its people new ids.
