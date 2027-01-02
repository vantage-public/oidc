# SCIM

A restaurant's HR system hires Lucas as a cook. Nobody sets him up anywhere else: HR tells the identity provider, the provider puts him in the Kitchen team, and an invite lets him choose a password. His first sign-in to the kitchen rota shows his shifts. When HR moves him out of the kitchen, the rota turns him away at his next sign-in. When HR fires him, the rota signs him out at once, with the page still open, and the provider won't sign him in again.

HR talks to the provider over SCIM 2.0, the protocol HR systems and directories use to provision accounts. It has no secret. It proves who it is with its platform's token, as 10's apps do.

## Run it

You need `sqlite3`, an Enterprise `vantage-server` for the provider, and a Python with `httpx` and `cryptography`. Only Vantage's own provider can do this: see [Provider](#provider).

```sh
PROVIDER=idp IDP_SERVER=/path/to/enterprise/vantage-server PYTHON=/path/to/python ./start.sh
```

It starts three things, and stops them together:

- the provider, `idp/`, at http://127.0.0.1:8212, with its admin desk on http://127.0.0.1:8312/admin;
- the HR system's platform on 8412 (`workload/issuer.py`), which writes HR's token to `data/tokens/hr` (and one for `timesheets`, which the tests use);
- the kitchen rota at http://localhost:8112 (`rota/`, a Vantage app, which any `vantage-server` runs).

HR itself is a command, `hr/hr.py`, run when something happens.

## Try it

- Open http://localhost:8112 and sign in as `lucas@example.com`: the provider doesn't know him.
- Hire him: `$PYTHON hr/hr.py hire lucas`. `$PYTHON hr/hr.py list` shows the people HR made. Maya, Omar and Sara were there before HR, and SCIM doesn't see them.
- Invite him, as the provider's admin would: `curl -H 'Authorization: Bearer demo-only-admin-token-never-reuse' -H 'Content-Type: application/json' -d '{"person": "<his id from hr.py hire>"}' http://127.0.0.1:8312/admin/invite`. The mail it would send is at `/admin/mail`: open `http://127.0.0.1:8212/setup?code=<code>&return_to=http://127.0.0.1:8212/setup/<setup>`, press Continue, and choose a password.
- Sign in to the rota as `lucas@example.com` with it: his shifts are in bold.
- Fire him: `$PYTHON hr/hr.py fire lucas`. Reload the rota: he is signed out. Signing in says "this account is switched off".
- `hr.py hire lucas` again switches him back on. He has to sign in again.
- `hr.py team lucas none` takes him out of the kitchen: at his next sign-in, "The rota is for the kitchen team". `hr.py team lucas Kitchen` puts him back.
- Sign in as `maya` (password `demo`): the rota turns her away, as she isn't in the Kitchen team. `sara` is, from before HR.

## How it's built

**HR's records.** `hr/staff.json` has each person's employee number, email, name and team. The employee number is the SCIM `externalId`.

**HR's token.** HR is app `hr` in `idp/api/idp.yaml`. It proves itself with the token of service account `system:serviceaccount:people:hr`, from the issuer the provider trusts as `workload_issuers.people`, and asks for `client_credentials` with `resource=http://127.0.0.1:8212/scim/v2`:

```yaml
workload_issuers:
  people: { issuer: "http://127.0.0.1:8412", audience: "${profile.issuer}" }
apps:
  hr:
    client_assertion: { issuer: people, subject: "system:serviceaccount:people:hr" }
    grant_types: [client_credentials]
  timesheets:                # another service on HR's platform
    client_assertion: { issuer: people, subject: "system:serviceaccount:people:timesheets" }
    grant_types: [client_credentials]
scim: {}
hook:
  allow: |
    if grant == "client_credentials" {
      return app.id == "hr" && resource.ends_with("/scim/v2");
    }
    resource == app.id || app.audience.contains(resource)
  claims: |
    let groups = person.groups ?? [];
    #{ roles: if groups.contains("Kitchen") { ["cook"] } else { [] } }
```

The `allow` hook is the one rule for who gets a `client_credentials` token, and for what: HR, for SCIM. `timesheets` proves itself the same way and has the same grant, and still gets no SCIM token: the tests check it. SCIM asks the hook again at each request. With an `allow` hook, the hook decides resources for every grant, so its last line keeps the default rule for the rota's sign-ins and refreshes: a token for the app itself, or for an address in its `audience`. Ending with `true` would hand any app a token for any `resource` it asked for.

`hr.py hire` sends:

```
GET   /scim/v2/Users?filter=externalId eq "hr-1042"     already there?
POST  /scim/v2/Users        { externalId, userName: email, name, active: true }
PATCH /scim/v2/Groups/Kitchen   add members [{ value: <user id> }]
```

The user becomes a row in the provider's people table (`idp/table/person.yaml`) with `external_id` set, and Kitchen goes into that row's `groups` list. The `claims` hook turns Kitchen into the role `cook`, so there is no grants table. `hr.py fire` sends `PATCH /Users/<id>` with `active: false`, which lands in `enabled`. `hr.py team` adds or removes the group member, which edits the `groups` list.

**The invite.** A hire has no way to sign in yet. `idp/action/invite.yaml` is one `atomic` step: an `invite` row (`type: token`, its `secret` the code, a week to run), a pending `password` row (no `subject` yet), and a row in `mail_outbox` with both. The admin desk runs it (`POST /admin/invite`); a deployment would run it from a worker over new people, since a table's own hooks can't write other tables. The link, `{issuer}/setup?code=…`, signs Lucas in to the provider only (a token reaches no app), and goes on to `/setup/<id>` of the pending row, where he chooses a password. Its login is his email. His first password sign-in switches the invite off.

**The rota** (`rota/`) is a Vantage app with `login: true` and `backchannel_logout: true`, and no sign-in action of its own:

```yaml
session:
  table: session
  identity: person
  methods: auth_method
  fields:
    person_id: {}
    name: { from: person.name }
  hook:
    first_sign_in: |
      #{ create: #{ name: proof.name ?? proof.email } }
    sign_in: |
      if !(proof.roles ?? []).contains("cook") { throw "The rota is for the kitchen team."; }
      #{}
```

A cook's first sign-in adds them to `person`, with a row in `auth_method` for their account at the provider. The `sign_in` hook lets in only cooks, at every sign-in. Its session rows keep the provider's `iss`, `sub` and `sid`, so a logout token from the provider finds them.

## What the framework does

- Takes SCIM requests only with a token for `{issuer}/scim/v2` that the `allow` hook let through, made for an app that proved itself. Anything else gets a 401.
- Shows SCIM only the people with an `external_id`. Anyone else is a 404, never listed, and can't be changed. A new user whose email someone already has is a 409.
- Writes users into the people table through its own build, so the table's hooks run, and groups as names in each person's `groups` list.
- When someone is switched off, by SCIM or any other write, ends every SSO session, refresh token and offline session they have before it answers, and sends a back-channel logout to each app that had one. Switching them back on restores none.
- Invites: the code stored as its hash, used before its `expires_at`, switched off at the first real sign-in. The pending password row is completed only for the person the invite signed in.
- At the rota: checks each logout token's signature, issuer, audience and events, and ends the session it names.

The standards: [RFC 7643](https://www.rfc-editor.org/rfc/rfc7643) and [RFC 7644](https://www.rfc-editor.org/rfc/rfc7644) (SCIM), [OpenID Connect Back-Channel Logout](https://openid.net/specs/openid-connect-backchannel-1_0.html).

## What stays yours

Who is hired and in which team (HR), which team is which role (the `claims` hook), who may call SCIM (the `allow` hook), how an invite reaches the hire (the mailer), and what the role lets someone do (the rota's `sign_in` hook).

## Good to know

- Taking someone out of the Kitchen team leaves their open sessions alone: the rota turns them away at their next sign-in. Firing is what ends sessions.
- SCIM may switch back on the people it made, and it owns every group name: a group HR names is the same group a person from before HR is in.
- A hire's login is their email, as HR wrote it. The people from before HR sign in with their username.
- The HR platform is 10's workload issuer on a port of its own, 8412. The provider caches each issuer's key, so two issuers at one address would have it refuse one of them for a while.
- SCIM's `DELETE /Users/<id>` is soft: it switches the person off, the same as `active: false`.
- The provider keeps everything in memory (`idp/datasource/memory.yaml`): a restart forgets every hire, invite and password set since, and starts again from `idp/seeds/`.

## Before you deploy

- Use your HR system's SCIM connector, pointed at `https://<provider>/scim/v2`, with its platform's token as the proof.
- Keep the provider's tables on a `surreal-db` datasource, so hires and passwords survive a restart.
- Send the invites: a mailer over `mail_outbox`, with the provider's https address in the link. Have it delete each `mail_outbox` row once the mail is sent: the row keeps the code in plain text (only the `invite` row hashes it), so anyone who reads the table could sign in as the hire until the invite is used.
- Serve the rota over https, and give it a back-channel logout URI the provider can reach.
- Decide whether leaving a team should end sessions too. Here it doesn't.
- Leave out `idp/api/admin.yaml`: it is a test fixture, and its published token lets anyone read every invite.

## Provider

Only `PROVIDER=idp`: this example has no `keycloak/realm.json`, so `start.sh` refuses `PROVIDER=keycloak`, and the tests skip there (C29). Keycloak 26.8.4, the one in `../../provider/compose.yaml`, lists a `scim-api` feature (on by default), which this example doesn't try.

## Tests

With the apps running, set up as in [01](../01-sign-in/README.md#tests) with `cryptography` as well, run `PROVIDER=idp pytest tests`. They hire, invite, move and fire Lucas, and leave him hired, in the Kitchen team.

## Reset

Stop `start.sh` and start it again: the provider starts from `idp/seeds/`, so HR's people go. With it stopped, `rota/seed.sh` rebuilds the rota's database.
