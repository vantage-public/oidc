# One-time code

A family keeps a safe. A password alone doesn't open it: it also takes the one-time code on Maya's phone. So the app asks how someone signed in, not only who they are.

The provider's ID token says so in its `amr` claim: `["pwd"]` is a password, `["pwd", "otp"]` a password and a one-time code. The session keeps the answer, and a rule on the table of what's inside refuses without it.

**The phone shows a code, and the provider asks for it**

![The page with a phone showing a one-time code, and a popup of the provider's form with the same code typed in.](../../docs/screenshots/08-enter-the-code.png)

**The code opens the safe**

![The safe with its door open: a ring, passports, money, a car key and biscuits, each with a button to take it out.](../../docs/screenshots/08-safe-open.png)

## Run it

As in [01](../01-sign-in/README.md):

```sh
./start.sh
```

It imports this example's realm, `keycloak/realm.json`, the first time. The app is at http://localhost:8108.

## Try it

The accounts are `maya` and `omar`, password `demo`.

- Press "Open the safe". The provider's form opens in a popup. Sign in as `maya` and type a wrong code. The form asks again, and the app never hears of it.
- Type the code from the phone. The popup closes and the door swings open.
- Take something out. It's gone from the safe for good, until you stop the app and run `./seed.sh`.
- Press "Lock it", then sign in again with the same code. It's refused: each code works once.
- Lock it, or press "Try as someone else", and sign in as `omar`. Omar has no phone, so the password is enough to sign in, but the safe stays shut.
- Still as Omar, open http://localhost:8108/api/contents. The answer is a 403 with no contents: the server decides, not the page.

## How it's built

There is no sign-in script. `application.yaml` reads `amr` from the ID token and puts the answer on the session:

```yaml
session:
  table: session
  identity: person
  methods: auth_method                     # one row per account: `kind` is the issuer
  fields:
    person_id: {}
    code_used: {}                          # did they enter a one-time code? set at sign-in
  hook:
    first_sign_in: |                       # no row for this account yet: a new person
      #{ create: #{ name: proof.name ?? proof.preferred_username } }
    sign_in: |                             # `amr` says how: ["pwd"], or ["pwd", "otp"]
      #{ code_used: (proof.amr ?? []).contains("otp") }
```

`proof` is the ID token's claims. The `sign_in` hook runs at every sign-in and its map is laid over the session's fields. A person is made at their first sign-in, with a row in `table/auth_method.yaml` for their account at the provider; with one `oidc_provider:`, the row's `kind` is the provider's issuer.

`table/item.yaml` asks for it:

```yaml
invariants:
  id:            # on every read and write, whichever API or action makes it
    script: if !session.code_used { fail("The safe opens only with a one-time code."); }
```

So the API needs no check of its own to list the items or take one out. By itself, the API only checks that someone is signed in, and Omar is:

```yaml
entities:
  - name: contents         # GET /api/contents, DELETE /api/contents/{id}
    observe: item
    params: { columns: [icon, name], default_sort: id }
    methods: [list, delete]
```

`code_used` is a session field in `application.yaml`, and a column in `table/session.yaml` and `seeds/schema.sql`:

```yaml
code_used: { type: bool }
```

At the provider, Keycloak needs two things before it sends `amr`, both in `keycloak/realm.json`:

- The "Authentication Method Reference (AMR)" mapper on the client.
- A reference value on each step of the sign-in flow: `default.reference.value` (`pwd`, `otp`) and `default.reference.maxAge`, how many seconds it counts.

The flow asks for a code from everyone who has a phone set up.

### Why a popup

By default Keycloak refuses to be shown inside another site's page, so nobody can wrap a fake page around its form. The button opens `/api/login?return_to=/signed-in.html` in a window of its own. After sign-in, `signed-in.html` tells the page and closes.

## Good to know

- The phone is pretend. `web/phone.html` does the real sum ([RFC 6238](https://www.rfc-editor.org/rfc/rfc6238)) from the demo key in the realm file. With a real phone, the person scans a QR code from the provider, and the app never sees the key.
- A provider that sends no `amr` leaves the safe shut, and providers use different values. Adapt the check to yours. [RFC 8176](https://www.rfc-editor.org/rfc/rfc8176) lists the standard ones.
  - [Google](https://developers.google.com/identity/openid-connect/openid-connect) sends it only when the request asks for it and it's turned on in settings. Its values include `pwd` and `mfa`, but not `otp`.
  - [Entra ID](https://learn.microsoft.com/en-us/entra/identity-platform/optional-claims-reference) has `amr` as an optional claim. A code from an authenticator app is `totp` with `mfa`, not `otp`.
  - [Okta](https://developer.okta.com/docs/api/openapi/okta-oauth/guides/overview/) puts it in the ID token, and `otp` is one of its values.
- `authorize_params: { prompt: login }` in `application.yaml` asks for a new code each time. Without it, someone already signed in at the provider would get in without a new one, and once `maxAge` has passed, `amr` no longer names it.
- The code opens this whole session, until sign-out or the session ends. [04](../04-logout/README.md) shows a shorter life.
- `bruteForceProtected` in the realm limits guessing: ten wrong tries, and the account is locked for a while. Two wrong tries within a second would lock it too, which is a good default. The realm turns that off with `quickLoginCheckMilliSeconds: 0`, because the tests are that fast.
- A person with a password and no phone could ask Keycloak to set up a phone of their own, and open the safe with that. So the realm turns off the required action "Configure OTP". The realm also lists the ones it needs, because Keycloak leaves out most of those that aren't listed: without "Update Password", nobody is asked to change a temporary password.
- Everyone with an account at the provider can sign in, and everyone with a phone can open the safe. To let in only some of them, see [01](../01-sign-in/README.md) and [02](../02-groups/README.md).
- The API is at `/api`, because one at `/` takes every short path and the page has more files than `index.html`.

## Before you deploy

As in [01](../01-sign-in/README.md#before-you-deploy), with these differences:

- The redirect address is `https://<your host>/api/callback`. Register `https://<your host>/` too, as the address to return to after sign-out.
- Remove the pretend phone: `web/phone.html`, and its frame and the demo hints in `web/index.html`. With `idp/`, remove Maya's seeded phone too, `m-maya-otp` in `idp/seeds/auth_method.yaml`.
- If you deploy `idp/` too, leave out `idp/api/admin.yaml`: it is a test fixture, and its published token lets anyone read everyone's email.
- Decide how people get their phone set up. Turn Keycloak's required action "Configure OTP" back on, and they can do it themselves, after signing in with the password alone. So whoever has the password first can set up the phone. Have people do it when they get their account, or check who they are first. The code counts from their next sign-in.

## Provider

`./start.sh` uses Keycloak. To use Vantage's own identity provider instead:

```sh
PROVIDER=idp IDP_SERVER=/path/to/enterprise/vantage-server ./start.sh
```

It serves this example's provider, `idp/`, at http://127.0.0.1:8208, and the same tests pass. `idp/api/idp.yaml`:

```yaml
kind: idp
idp:
  tables: { people: person, methods: auth_method }
  apps:
    safe:
      client_secret: "${secret.oidc_client}"
      redirect_uris: [http://127.0.0.1:8108/api/callback, http://localhost:8108/api/callback]
      post_logout_redirect_uris: [http://127.0.0.1:8108/, http://localhost:8108/]
  methods:
    password: { type: password }
    otp:
      type: otp
      hook:
        setup: |
          #{ secret: otp::uri(#{ issuer: "Safe", account: person.email }) }
  hook:
    sign_in: |
      let has_otp = table("auth_method")
        .where("person", person.id).where("kind", "otp")
        .where("enabled", true).where("subject", "!=", "")
        .count() > 0;
      if has_otp && !methods.contains("otp") { require("otp"); }
```

- A phone is a row in `auth_method` of kind `otp`. Its `secret` is the phone's `otpauth://` URI, the text a QR code carries, sealed by the provider so that only it can read it. The URI says everything about the codes: time-based, 6 digits, every 30 seconds, SHA-1.
- The `sign_in` hook is where "two-factor on" is decided: whoever has a set-up `otp` row is asked for a code after the password (`require("otp")`), and the ID token's `amr` is then `["pwd", "otp"]`, as at Keycloak. To ask it of everyone, drop `has_otp`; people without a phone then can't sign in at all.
- Maya's phone is seeded (`m-maya-otp` in `idp/seeds/auth_method.yaml`): the demo key `web/phone.html` uses, sealed with the demo key secret once and pasted in. Omar has a password only.
- To give someone a phone of their own, add a pending row for them (their `person`, `kind: otp`, no `subject`) and open `http://127.0.0.1:8208/setup/<row id>` signed in at the provider as them. The page shows a fresh URI from the `setup` hook, and asks for its first code. Nobody can add a phone to their own account without such a row.
- Each code works once. Five wrong codes within 15 minutes lock the person's code entry for 15 minutes, right codes too.
- `prompt: login` works as at Keycloak: each sign-in asks for the password and the code again.
- The provider keeps everything in memory and starts from the seeds each time, so a restart forgets used codes and locks.

A person is made at their first sign-in at either provider: after switching providers, run `./seed.sh` with the app stopped.

## Tests

With the app running, set up as in [01](../01-sign-in/README.md#tests), run `pytest tests`. The provider takes each code once, so after about three runs within 30 seconds they ask you to wait. Run them with the same `PROVIDER` as the app:

```sh
PROVIDER=keycloak pytest tests    # or PROVIDER=idp
```

With `idp`, one test (Keycloak's page for adding a phone) is skipped: that provider has no such page.

## Reset

With the app stopped, rebuild the database with `./seed.sh`. To forget changes made in Keycloak (every example's realm), run `docker compose -f ../../provider/compose.yaml down`, then `./seed.sh` again: Keycloak gives its people new ids.
