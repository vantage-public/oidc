# Device code

A label printer on the warehouse floor has no keyboard and no browser. It shows a short code, a picker scans it with their phone and approves it, and from then on every label the printer prints carries that picker's name. The printer stays signed in when it restarts. If it walks off, or a picker leaves, a supervisor forgets it at the device desk.

The printer is `printer.py`, a small Python tool. The floor is a Vantage API it calls.

## Run it

As in [01](../01-sign-in/README.md):

```sh
./start.sh                                                           # Keycloak
PROVIDER=idp IDP_SERVER=/path/to/enterprise/vantage-server ./start.sh # Vantage's own provider
```

It starts the provider, seeds the database the first time (and again when `PROVIDER` changes) and serves the floor's API at http://127.0.0.1:8109. With `PROVIDER=idp` the provider is `idp/` at http://127.0.0.1:8209, and its device desk is on http://127.0.0.1:8309/desk. With Keycloak everything but the desk works: its admin console stands in for it.

The tools need `httpx`, as the tests do (see [Tests](#tests)).

## Try it

Print a label (with Keycloak, leave `ISSUER` out):

```sh
ISSUER=http://127.0.0.1:8209 python3 printer.py 4411-B C-14 3
```

The printer shows an address and a code, such as `KBDR-TWXN`. Open the second address it shows (the one a QR code would hold) in a browser, sign in as `maya` with the password `demo`, then approve. The provider warns you to approve only a code you asked for yourself. Within five seconds the printer prints:

```
3 x 4411-B from C-14, picked by Maya Lind
```

- Run it again: no code this time. The refresh token in `data/printer.json` signs it in.
- Approve as `noor`, who works in the office: the printer is signed in, but the floor refuses it.
- Press "Deny" instead: the printer says the code was turned down.
- At the desk, as the supervisor `omar` (with `PROVIDER=idp`):

  ```sh
  python3 desk.py               # Maya's printer, and when it was last used
  python3 desk.py forget <id>
  ```

  The desk signs in with a code too. After `forget`, the printer shows a new code the next time it starts. At the desk, `maya` sees only her own printers.

## How it's built

`printer.py` asks the provider for a code (`POST /device_authorization`), shows it, and polls `/token` every `interval` seconds until someone decides. On `slow_down` it waits 5 seconds longer. It asks for `scope=openid offline_access`, so it gets an offline session: a refresh token that outlives the picker's sign-in on the phone. It keeps only that token, in a file only its own account can read, and trades it for an access token each time it starts. The refresh token changes at every use, so it writes the new one back.

`api/floor.yaml` takes the printer's access token, as 06 takes an agent's:

```yaml
routes:
  POST /print_label: print_label
auth:
  oidc:
    token: access
    trust:
      - issuer: "${profile.issuer}"   # ISSUER in start.sh
        audience: floor               # tokens made for the floor, not for another app
```

`application.yaml` says who a token is:

```yaml
session:
  identity: picker
  methods: auth_method
  fields:
    picker_id: { from: person.id }
    picker_name: { from: person.name }   # what the labels say
  hook:
    first_sign_in: |                     # an account with no row: not a picker here
      #{ refuse: "You aren't on the pickers list yet. Ask your supervisor to add you." }
```

`table/auth_method.yaml` has a row for each picker's account at the provider: for a token from `trust:`, the row's `kind` is the token's issuer, and its `subject` the issuer and `sub`. `seed.sh` writes them for the provider `PROVIDER` names:

| person | kind | subject |
|---|---|---|
| p-21 | http://127.0.0.1:8209 | http://127.0.0.1:8209\|maya |
| p-14 | http://127.0.0.1:8209 | http://127.0.0.1:8209\|ines |

A token whose account has no row is refused with the hook's words, so Noor's printer signs in, and the floor turns it away. `table/label.yaml` has a rule that each printer lists and prints only for its own picker.

### The provider: `idp/`

`idp/api/idp.yaml`:

```yaml
kind: idp
idp:
  tables: { people: person, methods: auth_method }
  apps:
    label-printer:
      grant_types: [device_code, refresh_token]
      audience: [floor]
    device-desk:
      grant_types: [device_code]
      audience: [desk]
  methods:
    password: { type: password }
    device:
      type: device
      hook:
        setup: |
          #{ expires_at: now() + duration("30d") }
        use: |
          #{ expires_at: min(now() + duration("30d"), method.created_at + duration("365d")) }
```

Only apps that list `device_code` may use the device grant, and only those with `refresh_token` may ask for `offline_access`. Neither app has a secret or a redirect. `audience: [floor]` puts `floor` in the printer's access tokens, as Keycloak's audience mapper does.

An approved printer is a row of the methods table, `kind: device`, added when it first gets a refresh token: its `person` is who approved it, `subject` its offline session, `app` `label-printer`, and `secret` the hash of its current refresh token, rewritten at every refresh. An old refresh token used again switches the row off. The hooks set how long a printer stays signed in: `setup` gives the new row 30 days, and `use`, at every refresh, 30 days from then, never past a year from approval.

The device desk is another API of the same project, `idp/api/desk.yaml`, served by the same vantage-server on 8309: an ordinary API over the methods table.

```yaml
kind: rest
path: /desk
entities:
  - name: printers          # GET /desk/printers?app=label-printer, DELETE /desk/printers/{id}
    observe: auth_method
    params:
      columns: [id, person, kind, app, subject, created_at, last_used_at, expires_at]
      filter: [kind, app]
    methods: [list, delete]
auth:
  oidc:
    token: access
    trust: [{ issuer: self, audience: desk }]
```

`issuer: self` takes the provider's own tokens, whose `sub` is the person's row id, so the desk needs no methods table of its own. The table's own rules say who sees what (`idp/table/auth_method.yaml`, with `supervisor` a column of `idp/table/person.yaml`, and the session in `idp/application.yaml`):

```yaml
invariants:
  person:
    script: |
      table.where("kind", "device");
      if !session.supervisor { table.where("person", session.person_id); }
```

A supervisor sees every printer, anyone else their own, and nobody sees a `secret`. Deleting a printer's row ends its offline session and every refresh token it holds.

## What the framework does

- Hands out the device code and an 8-letter user code without vowels. The code lasts 10 minutes. One address may hold at most 100 codes for a client that nobody has entered yet.
- Answers `authorization_pending`, `slow_down`, `access_denied` and `expired_token`, and gives the tokens once.
- Shows the person what they approve: the client, the scopes, the address the printer asked from and how long ago, and a warning against codes someone else sent. The page can't be framed, and a post from another site is refused.
- Locks a person out of code entry after 5 wrong codes, for 15 minutes, so nobody can guess a printer's code from a signed-in phone.
- Keeps the offline session for 30 days from its last use, and at most a year. Logging out on the phone leaves it alone, unless that happens within two minutes of the printer getting its tokens: the provider can't tell whether the sign-out was meant to stop them, so it ends the offline session too. A refresh token used twice ends it.
- Keeps each approved printer as a row of the methods table, and ends its offline session with all its refresh tokens when the row is deleted or switched off.
- Checks the printer's access token at the floor: signature, issuer, audience, expiry.

The standard: [RFC 8628](https://www.rfc-editor.org/rfc/rfc8628), the OAuth 2.0 device authorization grant.

## What stays yours

Who picks on the floor (`picker`, and their accounts in `auth_method`), who is a supervisor (`person.supervisor` at the provider), how long a printer stays signed in (the `device` hooks), and the labels.

## Good to know

- A forgotten printer's last access token still works until it expires, 10 minutes at most. To stop it sooner, take the picker off `picker`: the floor refuses them on the next request.
- The desk lists a printer by who approved it and when. Two printers approved by one person look alike, apart from their times.
- Someone the floor turns away gets a plain 401, the same as a bad token (C19). So the printer doesn't sign in again on a 401: it would show code after code.
- `idp/` keeps everything in memory here, so restarting the provider signs every printer out. Put its people on a `surreal-db` datasource to keep them.
- Each code a printer asks for costs it some of its address's allowance, and so does each failed poll. Both tools wait as long as the provider's `Retry-After` says.

## Before you deploy

- Put the provider's tables on a `surreal-db` datasource, so printers stay signed in when it restarts.
- Put the printer's state file where only the printer's account can read it. It is as good as the picker's sign-in on that printer, for 30 days.
- Serve the floor over https, and set `ISSUER` and `FLOOR_URL` on each printer.
- Give the desk its own address, behind https, and keep the list of supervisors short.

## Provider

`./start.sh` uses Keycloak. To use Vantage's own identity provider, see [Run it](#run-it). What differs with Keycloak:

- The phone scans the code: Keycloak's page signs Maya in and asks "Do you grant these access privileges?". Typing the code on its `/device` page fails here with `client_not_found` in its log, so the test of wrong codes runs with `idp` only.
- `keycloak/realm.json` has the `label-printer` client with the device grant and an audience mapper for `floor`. Its people have the realm role `offline_access`, which offline tokens need, and fixed ids, which `seed.sh` writes into the floor's `auth_method` rows.
- There is no device desk: an administrator ends offline sessions in Keycloak's console. The desk's tests run with `idp` only.

## Tests

With the app running, set up as in [01](../01-sign-in/README.md#tests), run `pytest tests` with the same `PROVIDER`. They take about a minute: each sign-in waits for the printer's first poll. The one with wrong codes locks `ines` out for 15 minutes; it passes again within that time, and restarting the provider unlocks her.

## Reset

With the app stopped, `./seed.sh` rebuilds the database. Delete `data/printer.json` to make the printer forget its sign-in. Stopping `start.sh` stops `idp/` too, which forgets every printer. After `docker compose -f ../../provider/compose.yaml down`, Keycloak imports `keycloak/realm.json` again with the same ids (they are fixed in the realm file, unlike other examples'); run `./seed.sh` again anyway, with the app stopped, to start clean.
