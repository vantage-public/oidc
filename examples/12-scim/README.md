# SCIM

A restaurant's HR system hires Lucas as a cook. Nobody sets him up anywhere else: HR tells the identity provider, the provider puts him in the Kitchen team, and his first sign-in to the kitchen rota shows his shifts. When HR moves him out of the kitchen, the rota turns him away at his next sign-in. When HR fires him, the rota signs him out at once, with the page still open, and the provider won't sign him in again.

HR talks to the provider over SCIM 2.0, the protocol HR systems and directories use to provision accounts. It has no secret. It proves who it is with its platform's token, as 10's apps do.

## Run it

You need `sqlite3`, `vantage-server` built with Vantage Enterprise, and a Python with `httpx` and `cryptography`. Only Vantage's full provider can do this: see [Provider](#provider).

```sh
PROVIDER=idp VANTAGE_SERVER=/path/to/enterprise/vantage-server PYTHON=/path/to/python ./start.sh
```

It starts three things, and stops them together:

- the HR system's platform on 8114 (`workload/issuer.py`), which writes HR's token to `data/tokens/hr`;
- the provider (`../../provider/start.sh idp`);
- the kitchen rota at http://127.0.0.1:8113 (`rota/`, a Vantage app).

HR itself is a command, `hr/hr.py`, run when something happens.

## Try it

- Open http://127.0.0.1:8113 and sign in as `lucas`: "nobody here has that email". The upstream knows him, but the provider doesn't.
- Hire him: `$PYTHON hr/hr.py hire lucas`. Sign in again: his shifts are in bold.
- `$PYTHON hr/hr.py list` shows the people HR made. Maya, Omar and the others were there before HR, and SCIM doesn't see them.
- Fire him: `$PYTHON hr/hr.py fire lucas`. Reload the rota: he is signed out. Signing in says "this account is switched off".
- `hr.py hire lucas` again switches him back on. He has to sign in again.
- `hr.py team sara none` takes Sara out of the kitchen: at her next sign-in, "the rota is for the kitchen team".

## How it's built

**HR's records.** `hr/staff.json` has each person's employee number, email, name and team. The employee number is the SCIM `externalId`.

**HR's token.** HR is client `hr` (`provider/idp/seeds/seed.sql`), which proves itself with the token of service account `system:serviceaccount:people:hr`, from the issuer the provider trusts as `workload_issuers.people`. It asks for `client_credentials` with `resource=http://127.0.0.1:8191/scim/v2`. The provider makes that token only for an app in `scim.callers`, and SCIM takes only a token made for it.

**The provider's side** (`provider/idp/api/vantage_oidc.yaml`):

```yaml
scim:
  callers: [hr]
  groups:
    Kitchen: { client: rota, role: cook }
```

`hr.py hire` sends:

```
GET   /scim/v2/Users?filter=externalId eq "hr-1042"     already there?
POST  /scim/v2/Users        { externalId, userName: email, name, active: true }
PATCH /scim/v2/Groups/Kitchen   add members [{ value: <user id> }]
```

The user becomes a row in `vantage_oidc_person` with `external_id` set. Kitchen membership becomes a grant row: role `cook` in client `rota`. `hr.py fire` sends `PATCH /Users/<id>` with `active: false`. `hr.py team` adds or removes the group member, which writes or deletes the grant row.

**Signing in.** The upstream (the idp-mock) knows Lucas and Sara all along. The provider's `on_first_sign_in` (`provider/idp/lib/realm.rhai`) finds people by email in the directory. Before HR hires someone, there is nobody to find, and the provider refuses.

**The rota** (`rota/`) is a Vantage app with `auth: oidc` and `backchannel_logout: true`. Its `sign_in` action takes only an ID token with the role `cook`. Its session rows keep the provider's `iss`, `sub` and `sid`, so a logout token from the provider finds them.

## What the framework does

- Takes SCIM requests only with a token for `{issuer}/scim/v2`, made for a client in `scim.callers` that proved itself. Anything else gets a 401.
- Shows SCIM only the people with an `external_id`. Anyone else is a 404, never listed, and can't be changed.
- Writes users into the people table and Kitchen members into the grants table, each grant under an id of its own. A grant an admin wrote is never changed or removed.
- When someone is switched off, ends every SSO session, refresh token and offline session they have, and sends a back-channel logout to each app that had one. Switching them back on restores none.
- At the rota: checks each logout token's signature, issuer, audience and events, and ends the session it names.

The standards: [RFC 7643](https://www.rfc-editor.org/rfc/rfc7643) and [RFC 7644](https://www.rfc-editor.org/rfc/rfc7644) (SCIM), [OpenID Connect Back-Channel Logout](https://openid.net/specs/openid-connect-backchannel-1_0.html).

## What stays yours

Who is hired and in which team (HR), which team gets which role in which app (`scim.groups`), and what the role lets someone do (the rota's `sign_in`).

## Good to know

- The provider sends the logouts at its next token request, not when SCIM switches someone off (C28). `hr.py fire` checks the result with a new token, and that request sends them. Without it, the rota kept Lucas signed in until someone signed in somewhere.
- Taking someone out of the Kitchen team removes the grant, but leaves their open sessions alone: the rota turns them away at their next sign-in. Firing is what ends sessions.
- `username` in `vantage_oidc_person` may be empty, because SCIM doesn't write it (`provider/idp/seeds/schema.sql`).
- The HR platform is 10's workload issuer on a port of its own, 8114. The provider caches each issuer's key, so two issuers at one address would have it refuse one of them for a while.
- SCIM's `DELETE /Users/<id>` is soft here: it switches the person off, the same as `active: false`.

## Before you deploy

- Use your HR system's SCIM connector, pointed at `https://<provider>/scim/v2`, with its platform's token as the proof.
- Serve the rota over https, and give it a back-channel logout URI the provider can reach.
- Decide whether leaving a team should end sessions too. Here it doesn't.

## Provider

Only `PROVIDER=idp`. `start.sh` refuses the others, and the tests skip (C29):

- An `idp-mock` takes no `scim:`, and its people are fixed (C5).
- Keycloak serves no SCIM endpoint in this setup.

## Tests

With the apps running, set up as in [01](../01-sign-in/README.md#tests) (with `cryptography` as well), run `PROVIDER=idp pytest tests`. They hire, move and fire Lucas and Sara, and leave them as the last test did.

## Reset

With everything stopped, `../../provider/idp/seed.sh` rebuilds the directory (HR's people go), and `rota/seed.sh` the rota's database. Restarting the provider ends every session: they are kept in memory.
