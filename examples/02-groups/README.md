# Groups

Your company's provider already knows who works where. The `crew` table lists those of its groups that work at the theatre, and each row's `id` is the group's path, such as `/stage-crew`. Whoever is in one of them may enter. The app keeps no list of people who may.

**Maya signs in and sees the stage crew's shifts**

![Maya's page, headed Stage crew, with that crew's shifts](../../docs/screenshots/02-stage-crew.png)

**Omar signs in and sees the box office's shifts**

![Omar's page, headed Box office, with other shifts](../../docs/screenshots/02-box-office.png)

## Run it

As in [01](../01-sign-in/README.md), which also covers sessions, sign-out and deployment:

```sh
./start.sh
```

It imports this example's realm, `keycloak/realm.json` (realm `02-groups`), the first time. The app is at http://127.0.0.1:8102.

## Try it

- `maya` is in `stage-crew` and `omar` is in `box-office`. Each sees their own crew's shifts.
- `noor` is in no crew and is told to ask the front office.
- Add Maya to `box-office` in the [Keycloak admin console](http://localhost:8180/admin) (`admin` / `demo-admin`, realm `02-groups`) and sign in again. They see both crews' shifts. Take them out again before you run the tests.

## How it's built

There is no sign-in script. `application.yaml`:

```yaml
session:
  table: session
  identity: person
  methods: auth_method
  fields:
    person_id: {}
    crews: { list: true }
  hook:
    first_sign_in: |
      #{ create: #{ name: proof.name ?? proof.preferred_username } }
    sign_in: |
      let crews = table("crew").where("id", "in", proof.groups ?? []).ids();
      if crews.is_empty() { throw "You aren't in a crew yet. Ask the front office to add you to one, then sign in again."; }
      #{ crews: crews }
```

`table/auth_method.yaml` has one row for each account at the provider. At someone's first sign-in no row has their account as its `subject`, so `first_sign_in` runs: it makes their `person` row, and Vantage adds the method row for their account. From then on that row finds them. The email plays no part and isn't stored.

`sign_in` runs at every sign-in, once the person is known. `proof` is the provider's ID token. No script names a group, so letting a new crew in is one row in `crew`. When `sign_in` refuses, what `first_sign_in` made goes again, so a refused person leaves no row. Only groups found in `crew` reach the session; a person's other groups at the company don't.

`session.crews` is a list field. `table/shift.yaml` uses it in a condition:

```yaml
invariants:
  crew_id:       # on every read: a person sees their own crews' shifts
    script: table.where("crew_id", "in", session.crews);
```

The condition holds for every read of shifts. Someone in both groups sees both crews' shifts, and an empty list matches nothing.

A provider sends groups only when told to, and this is easy to miss. In `keycloak/realm.json`, the client has:

```json
"protocolMappers": [
  {
    "name": "groups",
    "protocol": "openid-connect",
    "protocolMapper": "oidc-group-membership-mapper",
    "config": {
      "claim.name": "groups",
      "full.path": "true",
      "id.token.claim": "true"
    }
  }
]
```

With `full.path` on, the claim says where the group is: `/stage-crew`. With it off, `/visitors/stage-crew` and `/stage-crew` would both be sent as `stage-crew`, and people in either would count as stage crew.

## Good to know

A changed group is noticed at the next sign-in, for the list of crews as well as for entry. An open session goes on until it ends, 8 hours at most. To end access at once, also delete the `person` row: a session without its person is signed out, and the person's method rows go with it.

The app is on `127.0.0.1`, not on a host name of its own: Vantage's provider takes only `127.0.0.1` and `localhost` as this machine (CONCERNS.md C2). Browsers share cookies between the ports of one host, so signing in here can sign you out of another example open on the same host. Run one at a time.

## What stays yours

- Which groups are crews, and the sentence people read when they're refused.
- Ending open sessions when someone leaves a group.
- Refreshing the stored name. It is copied at the first sign-in only.

## Before you deploy

- As in [01](../01-sign-in/README.md#before-you-deploy), with the client `groups` and its group mapper at your provider.
- If you deploy `idp/` too, leave out `idp/api/admin.yaml`: it is a test fixture, and its published token lets anyone put anyone in any group.

## Provider

`./start.sh` uses Keycloak. To use Vantage's own identity provider instead:

```sh
PROVIDER=idp IDP_SERVER=/path/to/enterprise/vantage-server ./start.sh
```

It serves this example's provider, `idp/`, at http://127.0.0.1:8202. `idp/api/idp.yaml`:

```yaml
kind: idp
idp:
  tables: { people: person, methods: auth_method }
  apps:
    groups:
      client_secret: "${secret.oidc_client}"
      redirect_uris: [http://127.0.0.1:8102/callback, http://localhost:8102/callback]
  methods:
    password: { type: password }
  hook:
    claims: |
      #{ groups: person.groups }
```

Groups belong to the person, as in Keycloak: `groups` is a list column of `idp/table/person.yaml`, seeded in `idp/seeds/person.yaml` (maya `["/stage-crew"]`, omar `["/box-office"]`, noor none). The `claims` hook puts them in every token, as Keycloak's group mapper does. To move someone to another crew, change their `groups` on the provider's admin desk, `idp/api/admin.yaml` on http://127.0.0.1:8302/admin, as the tests do:

```sh
curl -X PATCH -H 'Authorization: Bearer demo-only-admin-token-never-reuse' \
  -H 'Content-Type: application/json' -d '{"groups": ["/stage-crew", "/box-office"]}' \
  http://127.0.0.1:8302/admin/people/maya
```

The provider keeps everything in memory and starts from the seeds each time, so a restart undoes every change. A method row names the provider it was made at: after switching providers, run `./seed.sh` with the app stopped.

## Tests

With the app running, set up as in [01](../01-sign-in/README.md#tests), with the same `PROVIDER`:

```sh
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

The realm comes back on the next `./start.sh` with new ids for its people, so run `./seed.sh` again too: the method rows made at their first sign-in point at the old ids.
