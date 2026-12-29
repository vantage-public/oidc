# Device code

A label printer on the warehouse floor has no keyboard and no browser. It shows a short code, a picker scans it with their phone and approves it, and from then on every label the printer prints carries that picker's name. The printer stays signed in when it restarts. If it walks off, or a picker leaves, a supervisor forgets it at the device desk.

The printer is `printer.py`, a small Python tool. The floor is a Vantage API it calls.

## Run it

As in [01](../01-sign-in/README.md), with Vantage's own provider, because the device desk is part of it:

```sh
PROVIDER=idp VANTAGE_SERVER=/path/to/enterprise/vantage-server ./start.sh
```

It starts the provider (the device desk with it, on http://127.0.0.1:8199), seeds the database the first time and serves the floor's API at http://127.0.0.1:8109. With Keycloak or the `idp-mock`, everything but the desk works: see [Provider](#provider).

The tools need `httpx`, as the tests do (see [Tests](#tests)).

## Try it

Print a label:

```sh
ISSUER=http://127.0.0.1:8191 python3 printer.py 4411-B C-14 3
```

The printer shows an address and a code, such as `KBDR-TWXN`. Open the second address it shows (the one a QR code would hold) in a browser, pick `maya`, then approve. The provider warns you to approve only a code you asked for yourself. Within five seconds the printer prints:

```
3 x 4411-B from C-14, picked by Maya Lind
```

- Run it again: no code this time. The refresh token in `data/printer.json` signs it in.
- Approve as `noor`, who works in the office: the printer is signed in, but the floor refuses it.
- Press "Deny" instead: the printer says the code was turned down.
- At the desk, as the supervisor `omar`:

  ```sh
  ISSUER=http://127.0.0.1:8191 python3 desk.py               # Maya's printer, and when it was last used
  ISSUER=http://127.0.0.1:8191 python3 desk.py forget <id>
  ```

  The desk signs in with a code too. After `forget`, the printer shows a new code the next time it starts. Signing in to the desk as `maya` gets you nowhere.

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
      - issuer: "${profile.issuer}"              # ISSUER in start.sh
        audience: "${profile.floor_audience}"    # FLOOR_AUDIENCE in start.sh
        resolve: picker
```

`action/picker.yaml` finds the picker by the token's `iss` and `sub`, and refuses anyone who isn't one. It copies the name into the session too, for the label. `table/label.yaml` has a rule that each printer lists and prints only for its own picker.

The device desk is `provider/idp/api/desk.yaml`, in the provider's own project:

```yaml
# action/printers.yaml
for person in table("desk_person").list() {
  for s in idp::sessions(person.id) {
    if s.kind == "offline" && s.client == "label-printer" { printers.push(...) }
  }
}
# action/forget_printer.yaml
idp::forget_device(args.id);
```

`idp::sessions` and `idp::forget_device` reach only the provider in their own vantage-server process, so the desk runs there, as a second API beside realm `vantage-oidc` (`provider/start.sh`). It takes access tokens made for the desk's own sign-in tool, `device-desk`, and `action/supervisor.yaml` lets in only someone whose grant there has the role `supervisor`. `forget_printer` checks that the id is a printer's before it forgets it: `idp::forget_device` would end any offline session.

In `provider/idp/seeds/seed.sql`, `label-printer` and `device-desk` are clients of kind `local_tool`. Only that kind may use the device grant or ask for `offline_access`. They have no secret and no redirect.

## What the framework does

- Hands out the device code and an 8-letter user code without vowels. The code lasts 10 minutes. One address may hold at most 100 codes for a client that nobody has entered yet.
- Answers `authorization_pending`, `slow_down`, `access_denied` and `expired_token`, and gives the tokens once.
- Shows the person what they approve: the client, the scopes, the address the printer asked from and how long ago, and a warning against codes someone else sent. The page can't be framed, and a post from another site is refused.
- Locks a person out of code entry after 5 wrong codes, for 15 minutes, so nobody can guess a printer's code from a signed-in phone.
- Keeps the offline session for 30 days from its last use, and at most a year. Logging out on the phone leaves it alone, unless that happens within two minutes of the printer getting its tokens: the provider can't tell whether the sign-out was meant to stop them, so it ends the offline session too. A refresh token used twice ends it.
- Lists a person's sessions (`idp::sessions`), and ends one offline session with all its refresh tokens (`idp::forget_device`).
- Checks the printer's access token at the floor: signature, issuer, audience, expiry.

The standard: [RFC 8628](https://www.rfc-editor.org/rfc/rfc8628), the OAuth 2.0 device authorization grant.

## What stays yours

Who picks on the floor (`picker`), who is a supervisor (the grant in `device-desk`), and the labels.

## Good to know

- A forgotten printer's last access token still works until it expires, 10 minutes at most. To stop it sooner, take the picker off `picker`: the floor refuses them on the next request.
- The desk lists a printer with the browser that approved it, the picker's phone, not the printer itself (CONCERNS.md C18). Two printers approved from one phone look alike, apart from their times.
- Someone the floor turns away gets a plain 401, the same as a bad token (C19). So the printer doesn't sign in again on a 401: it would show code after code.
- The provider keeps offline sessions in memory here. Restarting it signs every printer out (C21).
- Each code a printer asks for costs it some of its address's allowance, and so does each failed poll. Both tools wait as long as the provider's `Retry-After` says.

## Before you deploy

- Run the provider with a store that keeps offline sessions when it restarts.
- Put the printer's state file where only the printer's account can read it. It is as good as the picker's sign-in on that printer, for 30 days.
- Serve the floor over https, and set `ISSUER` and `FLOOR_URL` on each printer.
- Give the desk its own address, behind https, and keep its supervisor grants short.

## Provider

`./start.sh` uses Keycloak. See the [top README](../../README.md#provider). What differs:

- With Keycloak, the phone scans the code: Keycloak's page signs Maya in and asks "Do you grant these access privileges?". Typing the code on its `/device` page fails here with `client_not_found` in its log, so the test of wrong codes is skipped. Keycloak writes `floor` into the token's `aud` (`provider/realm/vantage-oidc.json`). Its people have the realm role `offline_access`, which offline tokens need. There is no device desk: an administrator ends offline sessions in Keycloak's console.
- With `idp-mock`, the device grant and offline sessions work as with `idp`. A mock has no `idp::` functions, so there is no desk (C17), and its offline sessions end when it restarts.
- `seed.sh` links the pickers to the accounts of the provider `PROVIDER` names. `start.sh` seeds again when you change it.

## Tests

With the app running, set up as in [01](../01-sign-in/README.md#tests), run `pytest tests` with the same `PROVIDER`. They take about a minute: each sign-in waits for the printer's first poll. The one with wrong codes locks `ines` out for 15 minutes; it passes again within that time.

## Reset

With the app stopped, `./seed.sh` rebuilds the database. Delete `data/printer.json` to make the printer forget its sign-in. `../../provider/stop.sh` stops the provider, which forgets every printer.
