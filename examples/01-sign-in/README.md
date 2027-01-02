# Sign in

Your team signs in with accounts they already have at an OpenID provider. The provider says who they are; your app decides who gets in.

**People sign in at the provider**

![The demo provider's sign-in form](../../docs/screenshots/01-provider.png)

**Maya has an invite and sees the team's tools**

![The tool list, with Maya's name and a Sign out button](../../docs/screenshots/01-tools.png)

**Omar has an account at the provider but no invite**

![A page saying there is no account for this sign-in](../../docs/screenshots/01-no-access.png)

## Run it

You need Docker, `sqlite3` and `vantage-server` 1.25 or later. In this folder:

```sh
./start.sh
```

It starts Keycloak, imports this example's realm (`keycloak/realm.json`) the first time, seeds the database the first time and serves http://localhost:8101 until you press Ctrl-C.

If `vantage-server` isn't on the PATH:

```sh
VANTAGE_SERVER=/path/to/vantage-server ./start.sh
```

## Try it

All passwords are `demo`. Signing out of the app leaves the provider's session open, so the next sign-in asks for no password. Use a private window for each person and close it before the next. After a refusal, "Use another account" makes the provider ask again; in Keycloak, press the restart button beside the name to change person.

- `maya` gets in and sees the tools.
- `omar` has no invite and gets "No account for this sign-in."
- `noor` is invited but refused the same way, because the provider hasn't verified their email.
- After Maya has signed in once, change their email in the [Keycloak admin console](http://localhost:8180/admin) (`admin` / `demo-admin`, realm `01-sign-in`) and sign in again. They are still the same person.
- Open http://localhost:8101/tools while signed out and you're sent to the provider.

## How it's built

`application.yaml`:

```yaml
oidc_providers:
  login:                                     # the `kind` of its rows in auth_method
    issuer: "${profile.issuer}"              # ISSUER in start.sh
    client_id: sign-in
    client_secret: "${secret.oidc_client}"   # SECRET_OIDC_CLIENT in start.sh
session:
  table: session
  identity: person
  methods: auth_method                       # who signs in as whom: one row per account
  fields:
    person_id: {}                            # who it is: filled at every sign-in
    role: { from: person.role }              # copied at sign-in: a change applies from the next
```

The issuer and secret come from the environment, so a deployment changes them without editing files. Sessions point at your own `person` table, so the rest of the app deals in your people and not in provider accounts.

`api/public.yaml`:

```yaml
auth:
  session: { login: true }
```

There is no sign-in script. `table/auth_method.yaml` holds one row for each way a person signs in:

| id | person | kind | subject | email |
|---|---|---|---|---|
| i-1 | p-maya | login | | maya@example.com |
| i-2 | p-noor | login | | noor@example.com |

A row without a `subject` is an invite. When someone signs in at the provider and no row has their account as its `subject`, Vantage looks for an invite of that `kind` whose `email` is the one the provider vouches for, verified. It claims that row: the `subject` becomes the account (the provider's issuer and `sub`), and from then on that row says who they are, whatever their email becomes. Anyone else gets "No account for this sign-in."

The role is copied into the session at each sign-in, so a role change applies from the next one.

`table/session.yaml` has `created_at` and `last_seen_at`. Vantage writes them and expires sessions by them.

## What the framework does

- Serves `/login`, `/callback` and `/logout`.
- Handles state, nonce, PKCE and the code exchange.
- Checks the ID token's signature, issuer, audience and expiry.
- Finds the person by the `auth_method` row, or claims an invite, only for a verified email.
- Keeps the session in an HttpOnly cookie. The database holds only a hash of it.
- Refuses a write from another site by its `Origin`.
- Ends a session after 8 hours, or after 30 minutes unused.

The standards: the authorization code flow in [OpenID Connect Core, section 3.1](https://openid.net/specs/openid-connect-core-1_0.html#CodeFlowAuth), with PKCE from [RFC 7636](https://www.rfc-editor.org/rfc/rfc7636).

## What stays yours

Who is invited, and the roles. To invite someone, add their `person` row and an `auth_method` row with `kind: login`, their `email` and no `subject`; give it an `expires_at` if the invite should run out. Let only admins write that `email`: whoever may add a pending row can point someone else's address at their own account (vantage-application-settings, `references/sessions-and-audit.md`, "Guard `email`"). To stop someone signing in, set `enabled` to false on their row, or delete their `person` row, which ends their sessions too.

## Before you deploy

- Register the app at your own provider with the redirect address `https://<your host>/callback`. Set `ISSUER`, and `client_id` in `application.yaml`, to match.
- Set `SECRET_OIDC_CLIENT` from your secret store: 32 characters or more, never the demo one. Or [sign in without a client secret](../../docs/no-client-secret.md).
- Don't use `start.sh`, which is for this machine only. Run `vantage-server --static web`, without `--localhost`, behind https.
- If you deploy `idp/` too, leave out `idp/api/admin.yaml`: it is a test fixture, and its published token lets anyone change anyone's email.

## Provider

`./start.sh` uses Keycloak. To use Vantage's own identity provider instead:

```sh
PROVIDER=idp IDP_SERVER=/path/to/enterprise/vantage-server ./start.sh
```

It serves this example's provider, `idp/`, at http://127.0.0.1:8201 with an Enterprise vantage-server, and stops it with the app. The app itself still runs on any vantage-server. `idp/api/idp.yaml`:

```yaml
kind: idp
idp:
  tables: { people: person, methods: auth_method }
  apps:
    sign-in:
      client_secret: "${secret.oidc_client}"
      redirect_uris: [http://127.0.0.1:8101/callback, http://localhost:8101/callback]
  methods:
    password: { type: password }
```

The people are in `idp/seeds/person.yaml` and their passwords in `idp/seeds/auth_method.yaml`, the same as in `keycloak/realm.json`: sign in as `maya`, `omar` or `noor` with `demo`. Noor's `email_verified` is false there too. The provider keeps everything in memory and starts from the seeds each time, so a restart undoes every change.

To change someone's email there, use its admin desk, `idp/api/admin.yaml` on http://127.0.0.1:8301/admin, as the tests do:

```sh
curl -X PATCH -H 'Authorization: Bearer demo-only-admin-token-never-reuse' \
  -H 'Content-Type: application/json' -d '{"email": "maya.lind@example.org"}' \
  http://127.0.0.1:8301/admin/people/maya
```

An invite is claimed by the first provider it sees: after switching providers, run `./seed.sh` with the app stopped.

## Tests

With the app running, with the same `PROVIDER`:

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install pytest httpx
PROVIDER=keycloak pytest tests    # or PROVIDER=idp
```

## Reset

With the app stopped, rebuild the database:

```sh
./seed.sh
```

Forget changes made in Keycloak (every example's realm):

```sh
docker compose -f ../../provider/compose.yaml down
```

The realm comes back on the next `./start.sh` with new ids for its people, so run `./seed.sh` again too: the invites they claimed point at the old ids.
