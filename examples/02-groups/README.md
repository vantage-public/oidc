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

The app is at http://groups.localhost:8102. If you ran Keycloak from an earlier checkout, remove it first, so that it reads the new client:

```sh
docker compose -f ../../provider/compose.yaml down
```

## Try it

- `maya` is in `stage-crew` and `omar` is in `box-office`. Each sees their own crew's shifts.
- `noor` is in no crew and is told to ask the front office.
- Add Maya to `box-office` in the Keycloak console and sign in again. They see both crews' shifts. Take them out again before you run the tests.

## How it's built

`action/sign_in.yaml`:

```yaml
# Runs once the provider has signed someone in. Whoever is in a group listed in `crew` may enter.
kind: script
params: { id_token: { type: string }, provider: { type: string } }
returns: { token: { type: string } }
body: |
  let who = session.check_id_token(args.id_token);
  let crews = table("crew").where("id", "in", who.groups ?? []).ids();
  if crews.is_empty() {
    fail("You aren't in a crew yet. Ask the front office to add you to one, then sign in again.");
  }
  let id = session.find_identity(who);
  if id == () {
    id = session.sign_up(#{ name: who.name ?? who.preferred_username, iss: who.iss, sub: who.sub });
  }
  #{ token: session.create(id, #{ crews: crews }) }
```

No script names a group, so letting a new crew in is one row in `crew`. The crews are looked up before anything is written, so a refused person leaves no row. Only groups found in `crew` reach the session; a person's other groups at the company don't.

`session.crews` is a list field, `crews: { list: true }` in `application.yaml`. `table/shift.yaml` uses it in a condition:

```yaml
invariants:
  crew_id:       # on every read: a person sees their own crews' shifts
    script: table.where("crew_id", "in", session.crews);
```

The condition holds for every read of shifts. Someone in both groups sees both crews' shifts, and an empty list matches nothing.

A provider sends groups only when told to, and this is easy to miss. In `provider/realm/vantage-oidc.json`, the client has:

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

The `person` row is made at the first sign-in and found again by `iss` and `sub`. The email plays no part and isn't stored.

## Good to know

A changed group is noticed at the next sign-in, for the list of crews as well as for entry. An open session goes on until it ends, 8 hours at most. To end access at once, also delete the `person` row: a session without its person is signed out.

The host is `groups.localhost` because browsers share cookies between the ports of one host. On plain `localhost`, this app and 01 would sign each other out.

## What stays yours

- Which groups are crews, and the sentence people read when they're refused.
- Ending open sessions when someone leaves a group.
- Refreshing the stored name. It is copied at the first sign-in only.

## Provider

`./start.sh` uses Keycloak. To use Vantage's own identity provider instead, run `PROVIDER=idp ./start.sh` or `PROVIDER=idp-mock ./start.sh`, and open http://127.0.0.1:8102. See the [top README](../../README.md#provider). What differs:

- The app is on `127.0.0.1`, not `groups.localhost`, so it shares cookies with the other examples again (CONCERNS.md C2).
- With `idp`, a person's groups for this app are in their grant row for the client `vantage-groups` in `provider/idp/data/directory.db`. Change the row to move someone to another crew.
- An `idp-mock` gives each person the groups in its API file, and nothing changes them, so the tests that move people between groups are skipped there.

## Tests

With the app running, set up as in [01](../01-sign-in/README.md#tests) (with another provider, run them with the same `PROVIDER`):

```sh
pytest tests
```
