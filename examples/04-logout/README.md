# Logout

Consoles around Elm Row Hospital tell doctors where to go next. A doctor walks up and signs in, and reads the room, the patient and the time. The session ends in one of four ways: the doctor presses "Sign out", 20 seconds pass, the same doctor signs in at another console, or the provider signs them out.

**Walking away is enough**

![Two views of the ward console. First, Maya's next visit in room 2, with a Sign out button and the countdown marked. 20 seconds later, the page says they have been signed out, with no name or patient.](../../docs/screenshots/04-walks-away.png)

**One console at a time**

![Two consoles. The one in the lobby shows Maya Lind's next visit. The one on the ward says they have been signed out and offers a Sign in button.](../../docs/screenshots/04-another-console.png)

**A sign-out in Keycloak reaches the console**

![Keycloak's Sessions tab for maya with "Logout all sessions" marked, beside the ward console, which says they have been signed out.](../../docs/screenshots/04-at-the-provider.png)

## Run it

As in [01](../01-sign-in/README.md):

```sh
./start.sh
```

It imports this example's realm, `keycloak/realm.json` (realm `04-logout`), the first time. The app is at http://127.0.0.1:8104. Browsers share cookies between the ports of one host, and `localhost` is 01's.

The first visit starts 15 to 20 minutes after the database is seeded. For a fresh day, stop the app and run `./seed.sh`.

## Try it

- Sign in as `maya` or `omar`, who have visits, or as `noor`, who reads "No more visits today".
- Sign in as `maya` and walk away. At the next sign-in Keycloak shows Maya's name and asks only for the password. To be someone else, press "Restart login" beside the name, which ends Maya's session there and brings up the empty form.
- Press "Sign out" instead. That signs out at the provider too, so the next form is empty at once.
- Sign in as `maya`, then as `maya` again in a second browser. The first page closes. A page where `omar` is signed in isn't affected.
- To give yourself time, raise `max_age` in `application.yaml` and the same 20 in `action/my_visit.yaml`, then restart the app. Sign in, then in the [Keycloak admin console](http://localhost:8180/admin) (`admin` / `demo-admin`, realm `04-logout`) open Users, maya, Sessions and press "Logout all sessions". The page closes.

## How it's built

`application.yaml`:

```yaml
oidc_provider:
  issuer: "${profile.issuer}"              # ISSUER in start.sh
  client_id: front-desk
  client_secret: "${secret.oidc_client}"   # SECRET_OIDC_CLIENT in start.sh
  authorize_params: { prompt: login }      # always ask for the password
  logout_at_provider: true     # signing out here signs out at the provider too
  backchannel_logout: true     # and signing out there ends the session here
session:
  table: session
  identity: person
  methods: auth_method         # who signs in as whom: one row per account
  max_age: 20                  # seconds after signing in, even with the page open
  recheck_seconds: 1           # how often the server checks open pages
  fields:
    person_id: {}
    username: { from: proof.preferred_username }   # the rota in `visit` uses it
    created_at: {}
  hook:
    first_sign_in: |
      #{ create: #{ name: proof.name ?? proof.preferred_username } }
    sign_in: |
      session.end_all(person.id);
      #{}
```

There is no sign-in script. Everyone with an account may enter: `first_sign_in` makes a `person` row at the first sign-in, and Vantage adds a row to `table/auth_method.yaml` that finds them again from then on, as in [02](../02-groups/README.md#how-its-built).

`max_age` counts from sign-in, and working on the page doesn't extend it. When it passes, the server deletes the session row and closes the page's socket (code 1008). A copy of the cookie signs nobody in after that. The page has no say in it: its countdown only shows the time the server gave it.

`action/my_visit.yaml` works that time out. A script can't read `max_age`, so the 20 is written again there; change both:

```rhai
let ends = date(session.created_at).add_seconds(20);     // `max_age` in application.yaml
```

The `sign_in` hook ends the person's other sessions before the new one starts: one console at a time. Their pages close at the server's next check, within `recheck_seconds`. The app does this itself; Keycloak isn't involved. Two sign-ins at the same moment can both stay, until `max_age`.

A sign-out at the provider comes the other way. Keycloak posts a signed logout token to `/v1/backchannel-logout`. The server checks it, deletes the session with that `sid` and closes its page at once.

This works with several servers behind one address too. They share the `session` table, so it doesn't matter which one the provider reaches: with the row gone, the session is over on all of them. A page opened after that is signed out from the start. An open page closes at once on the server that got the logout, and within `recheck_seconds` on the others. The servers need a database they can share, not this example's SQLite file, and the same client secret.

A session the server ended leaves the doctor signed in at the provider. `prompt: login` makes the provider ask for the password every time, and the server refuses a sign-in where it didn't, so the next person at the console can't just carry on as Maya.

`table/session.yaml`:

```yaml
# One row per signed-in console. Vantage writes it all; `username` comes from the ID token.
datasource: main
title: Session
columns:
  id: { type: string, flags: [id] }
  person_id: { type: string, references: person }
  username: { type: string }           # as the provider gave it: the rota in `visit` uses it
  created_at: { type: timestamp }      # `max_age` counts from here
  last_seen_at: { type: timestamp }    # `idle` counts from here, 30 minutes unless set
  id_token: { type: string }           # `logout_at_provider` shows it to the provider
  iss: { type: string }                # `backchannel_logout` finds the row by `iss` and `sid`,
  sub: { type: string }                # or by `iss` and `sub` when the provider sends no `sid`
  sid: { type: string }                # the provider's id of the session it holds
```

"Sign out" is a form that posts to `/v1/logout`. It can't be a `fetch`, because the answer redirects to the provider.

## Good to know

- `recheck_seconds` is 30 unless set. At 1, each open page costs three small reads a second.
- The page pings the server every 3 seconds. When an answer is missing or the connection drops, it removes the name and visit, since the server can't reach it to close it.
- The rota finds a doctor by username. That's safe only because this Keycloak lets nobody change theirs. Where people can, tie the rows to `person_id` instead, which follows the account's method row.
- `idle` isn't set here. An open page counts as use, so it can't notice someone who walked away.
- Without `max_age` and `idle`, an app with `login:` gets 8 hours and 30 minutes. With a session table, `idle` is at least 120 seconds.
- A forged logout token gets a 400 and ends nothing.

The standards: [OpenID Connect RP-Initiated Logout 1.0](https://openid.net/specs/openid-connect-rpinitiated-1_0.html) and [Back-Channel Logout 1.0](https://openid.net/specs/openid-connect-backchannel-1_0.html).

## Before you deploy

- At your provider, register `https://<your host>/v1/callback` as the redirect address, `https://<your host>/` as the address after sign-out and `https://<your host>/v1/backchannel-logout` for back-channel logout.
- If you deploy `idp/` too, leave out `idp/api/admin.yaml`: it is a test fixture, and its published token lets anyone sign anyone out.
- The provider must be able to reach the app. A hosted provider can't call a laptop. Here Keycloak's container reaches it through `host.docker.internal`, tested on a Mac. Docker on Linux is untested and probably can't, as the app listens on loopback only.

## Provider

`./start.sh` uses Keycloak. To use Vantage's own identity provider instead:

```sh
PROVIDER=idp IDP_SERVER=/path/to/enterprise/vantage-server ./start.sh
```

It serves this example's provider, `idp/`, at http://127.0.0.1:8204. `idp/api/idp.yaml`:

```yaml
kind: idp
idp:
  tables: { people: person, methods: auth_method }
  apps:
    front-desk:
      client_secret: "${secret.oidc_client}"
      redirect_uris: [http://127.0.0.1:8104/v1/callback]
      post_logout_redirect_uris: [http://127.0.0.1:8104/]
      backchannel_logout_uri: http://127.0.0.1:8104/v1/backchannel-logout
  methods:
    password: { type: password }
```

The three addresses have the standard client metadata names; Keycloak's client has the same three. The provider runs on the same machine, so it reaches the app without `host.docker.internal`.

To sign a doctor out at the provider, as Keycloak's "Logout all sessions" does, the provider's project has an action, `idp/action/end_sessions.yaml`:

```yaml
kind: script
params: { person: { type: string } }
body: |
  #{ ended: idp::end_all(args.person) }
```

`idp::end_all` reaches the provider's sessions only in the provider's own process. So the admin desk, `idp/api/admin.yaml`, a `kind: rest` API served beside the provider, offers it as a route, and the tests use it:

```sh
curl -X POST -H 'Authorization: Bearer demo-only-admin-token-never-reuse' \
  http://127.0.0.1:8304/admin/end-sessions/maya
```

Every session of Maya's at the provider ends, and the console gets a back-channel logout.

The people and their passwords are in `idp/seeds/`. The provider keeps everything in memory and starts from the seeds each time, so a restart signs everyone out. After switching providers, run `./seed.sh` with the app stopped.

## Tests

With the app running, set up as in [01](../01-sign-in/README.md#tests), with the same `PROVIDER`:

```sh
pip install pytest httpx websockets
PROVIDER=keycloak pytest tests    # or PROVIDER=idp
```

No test waits for a session to grow old. They move the times in `data/app.db` instead.

## Reset

With the app stopped, rebuild the database (and start a fresh day):

```sh
./seed.sh
```

Forget changes made in Keycloak (every example's realm):

```sh
docker compose -f ../../provider/compose.yaml down
```

The realm comes back on the next `./start.sh` with new ids for its people, so run `./seed.sh` again too: the method rows made at their first sign-in point at the old ids.
