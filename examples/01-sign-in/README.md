# Sign in

Your team signs in with accounts they already have at an OpenID provider. The provider says who they are; your app decides who gets in.

**People sign in at the provider**

![The demo provider's sign-in form](../../docs/screenshots/01-provider.png)

**Maya has an invite and sees the team's tools**

![The tool list, with Maya's name and a Sign out button](../../docs/screenshots/01-tools.png)

**Omar has an account at the provider but no invite**

![A page saying omar@example.com has no access](../../docs/screenshots/01-no-access.png)

## Run it

You need Docker, `sqlite3` and `vantage-server` 1.21.4 or later. In this folder:

```sh
./start.sh
```

It starts Keycloak, seeds the database the first time and serves http://localhost:8101.

If `vantage-server` isn't on the PATH:

```sh
VANTAGE_SERVER=/path/to/vantage-server ./start.sh
```

## Try it

All passwords are `demo`. Signing out of the app leaves the provider's session open, so the next sign-in asks for no password. Use a private window for each person and close it before the next. After a refusal, "Use another account" makes the provider ask again; in Keycloak, press the restart button beside the name to change person.

- `maya` gets in and sees the tools.
- `omar` has no invite and gets "omar@example.com has no access".
- `noor` is invited but refused, because the provider hasn't verified their email.
- After Maya has signed in once, change their email in the [Keycloak admin console](http://localhost:8180/admin) (`admin` / `demo-admin`, realm `vantage-oidc`) and sign in again. They are still the same person.
- Open http://localhost:8101/tools while signed out and you're sent to the provider.

## How it's built

`application.yaml`:

```yaml
oidc_provider:
  issuer: "${profile.issuer}"              # ISSUER in start.sh
  client_id: sign-in
  client_secret: "${secret.oidc_client}"   # SECRET_OIDC_CLIENT in start.sh
session:
  table: session
  identity: person
  fields:
    person_id: {}
    role: {}
```

The issuer and secret come from the environment, so a deployment changes them without editing files. Sessions point at your own `person` table, so the rest of the app deals in your people and not in provider accounts.

`api/public.yaml`:

```yaml
auth:
  session: { sign_in: [sign_in], login: true }
```

The provider can't know who belongs on your team, so a script of yours runs before any session exists.

`action/sign_in.yaml`:

```yaml
# Runs once the provider has signed someone in. It decides whether they may enter, and as whom.
kind: script
params: { id_token: { type: string }, provider: { type: string } }
returns: { token: { type: string } }
body: |
  let who = session.check_id_token(args.id_token);
  let id = session.find_identity(who);
  if id == () {
    // Their first time here: an invite says which person they are.
    let invited = table("invite").where("email", who.email.to_lower()).first();
    if invited == () { fail(`${who.email} has no access`); }
    id = session.link_identity(invited.person_id, who);
  }
  #{ token: session.create(id, #{ role: session.identity(id).role }) }
```

The email is only needed to find the invite the first time. The role is copied into the session, so a role change applies from the next sign-in.

`table/person.yaml` has `iss` and `sub`, the link to the account at the provider. An email can change; these can't.

`table/session.yaml` has `created_at` and `last_seen_at`. Vantage writes them and expires sessions by them.

## What the framework does

- Serves `/login`, `/callback` and `/logout`.
- Handles state, nonce, PKCE and the code exchange.
- Checks the ID token's signature, issuer, audience and expiry.
- Keeps the session in an HttpOnly cookie. The database holds only a hash of it.
- Refuses a write from another site by its `Origin`.
- Ends a session after 8 hours, or after 30 minutes unused.
- Links a person by `iss` and `sub`, and only when the email is verified and matches.

The standards: the authorization code flow in [OpenID Connect Core, section 3.1](https://openid.net/specs/openid-connect-core-1_0.html#CodeFlowAuth), with PKCE from [RFC 7636](https://www.rfc-editor.org/rfc/rfc7636).

## What stays yours

Who is invited, and the roles. The invite is read only on the first sign-in, so deleting it later doesn't lock that person out. To remove someone, delete their invite and then their `person` row. That ends their sessions too.

## Before you deploy

- Register the app at your own provider with the redirect address `https://<your host>/callback`. Set `ISSUER`, and `client_id` in `application.yaml`, to match.
- Set `SECRET_OIDC_CLIENT` from your secret store: 32 characters or more, never the demo one. Or [sign in without a client secret](../../docs/no-client-secret.md).
- Don't use `start.sh`, which is for this machine only. Run `vantage-server --static web`, without `--localhost`, behind https.

## Provider

`./start.sh` uses Keycloak. To use Vantage's own identity provider instead, run `PROVIDER=idp ./start.sh` or `PROVIDER=idp-mock ./start.sh`, and open http://127.0.0.1:8101. See the [top README](../../README.md#provider). What differs:

- You pick a person instead of typing a password.
- With `idp`, Noor's email isn't verified in the provider's directory, so the app turns her away as with Keycloak. To change someone's email, change their row in the directory.
- An `idp-mock` counts every email as verified, and its people are fixed in its API file, so the tests for Noor and for a changed email are skipped there.

## Tests

With the app running (with another provider, run them with the same `PROVIDER`):

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install pytest httpx
pytest tests
```

## Reset

With the app stopped, rebuild the database:

```sh
./seed.sh
```

Forget changes made in the provider:

```sh
docker compose -f ../../provider/compose.yaml down
```
