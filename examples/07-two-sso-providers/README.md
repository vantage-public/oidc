# Two SSO providers

A company has two branches, EMEA and America, and each has its own SSO provider. This app is the company's equipment cupboard. Staff pick their branch, sign in at its provider, and see and take only what is at that branch.

**The page asks which branch you're at**

![The equipment cupboard asking which branch you're at, with an EMEA and an America button.](../../docs/screenshots/07-choose-a-branch.png)

**Each person sees their own branch**

![Two browser windows side by side, Maya Lind at EMEA and Omar Haddad at America, with different equipment.](../../docs/screenshots/07-own-branch.png)

## Run it

As in [01](../01-sign-in/README.md):

```sh
./start.sh
```

It imports the two branches' realms, `keycloak/emea.json` and `keycloak/america.json`, the first time. The app is at http://localhost:8107.

## Try it

All passwords are `demo`. EMEA has `maya` and `noor`. America has `omar`. Use a private window for each person, as in [01](../01-sign-in/README.md#try-it).

- Sign in as `noor` at EMEA and take a laptop. `maya` sees that Noor has it.
- Sign in as `omar` at America. The list is America's equipment, without Noor's laptop.
- Try `maya` at America. That provider has no such account, so its sign-in form refuses.
- Open http://localhost:8107/login, with no branch. The answer is a 400 that names both.

To put the equipment back, stop the app and run `./seed.sh`. After `docker compose -f ../../provider/compose.yaml down`, which forgets every realm, run `./seed.sh` again too: Keycloak gives its people new ids, so the old `auth_method` rows find nobody.

## How it's built

`application.yaml` has `oidc_providers:`, a map, in place of `oidc_provider:`:

```yaml
oidc_providers:                               # one per branch; the name is the branch's id
  emea:
    issuer: "${profile.emea_issuer}"          # EMEA_ISSUER in start.sh
    client_id: equipment
    client_secret: "${secret.emea_client}"    # SECRET_EMEA_CLIENT in start.sh
  america:
    ...                                       # the same three keys
```

`api/public.yaml` lists the ones it takes:

```yaml
auth:
  session:
    login: { providers: [emea, america] }   # /login/emea and /login/america
```

Each has its own callback too, `/callback/emea` and `/callback/america`. The page's two buttons are links to the two `/login` addresses.

There is no sign-in script. The rest of `application.yaml` says who a sign-in is, and at which branch:

```yaml
session:
  table: session
  identity: person
  methods: auth_method                        # one row per account: `kind` is the branch
  fields:
    person_id: {}
    branch: { from: method.kind }             # emea or america: the provider they signed in at
  hook:
    first_sign_in: |                          # no row for this account yet: a new person
      #{ create: #{ name: proof.name ?? proof.preferred_username, email: proof.email } }
```

`table/auth_method.yaml` has one row for each account at a branch's provider. Its `kind` is the provider's name in `oidc_providers:`, and its `subject` the account there (the provider's issuer and `sub`):

| person | kind | subject |
|---|---|---|
| 0194…a1 | emea | http://localhost:8180/realms/07-two-sso-providers-emea\|3f0c… |
| 0194…b7 | america | http://localhost:8180/realms/07-two-sso-providers-america\|9d21… |

The first time someone signs in, no row has their account, so `first_sign_in` runs: it makes a `person` from the token's name and email, and Vantage adds the row. From then on the row finds them. The session's `branch` is the row's `kind`.

One rule in `table/equipment.yaml` does the rest:

```yaml
invariants:
  branch:        # a person sees and takes only what is at their own branch
    script: table.where("branch", session.branch);
```

With several providers the session table also needs a `provider` column. Vantage fills it in.

Everyone with an account at a branch's provider gets in, so each issuer must be your company's own. To let in only some of them, see [01](../01-sign-in/README.md) (invites) and [02](../02-groups/README.md) (groups).

## Good to know

- Here both providers are one Keycloak with two realms, `keycloak/emea.json` and `keycloak/america.json`. In a real company they would be two separate services.
- An API with `login:` accepts only sessions from the providers it lists. Another API in the same app could be for one branch only.
- People are matched by their account, the `auth_method` row's `kind` and `subject`, never by email. Each provider decides which emails its accounts carry, so an email from one says nothing about an account at the other. `seeds/schema.sql` makes the pair unique.
- To let one person in from both branches, add a second `auth_method` row for them with the other `kind`. Their session's `branch` is still the one they signed in at.
- An answer from one provider is refused at the other's callback.
- To add a branch, add its provider to `oidc_providers:` and its name to `providers:`, and register `/callback/<name>`, as a full address, at the provider. Then add a button and a `BRANCHES` entry in the page, and equipment rows with that `branch`.

## Before you deploy

As in [01](../01-sign-in/README.md#before-you-deploy), once for each provider, with two differences:

- The redirect addresses are `https://<your host>/callback/emea` and `https://<your host>/callback/america`.
- With several providers, a server without `--localhost` needs a key for its login cookie. Make one with `openssl rand -base64 32`, set it as `SECRET_LOGIN_COOKIE` from your secret store, and name it in `api/public.yaml`:

  ```yaml
  login: { providers: [emea, america], cookie_key: "${secret.login_cookie}" }
  ```

  `./start.sh` needs the variable too, once the key is in the file.
- If you deploy `idp/` too, leave out `idp/api/admin.yaml`: it is a test fixture, and its published token lets anyone read everyone's details.

## Provider

`./start.sh` uses Keycloak. To use Vantage's own identity provider instead:

```sh
PROVIDER=idp IDP_SERVER=/path/to/enterprise/vantage-server ./start.sh
```

The two branches really are two providers: two `kind: idp` APIs of one project, `idp/`, served by one Enterprise vantage-server, EMEA at http://127.0.0.1:8207 and America at http://127.0.0.1:8257. A Vantage provider's issuer has no path, so the two can't share a port (CONCERNS.md C1). `idp/api/emea.yaml`:

```yaml
kind: idp
idp:
  issuer: "${profile.emea_issuer}"
  keys_secret: "${secret.emea_keys}"
  tables: { people: emea_person, methods: emea_auth_method }
  apps:
    equipment:
      client_secret: "${secret.emea_client}"
      redirect_uris:
        - http://127.0.0.1:8107/callback/emea
        - http://localhost:8107/callback/emea
  methods:
    password: { type: password }
```

`idp/api/america.yaml` is the same with America's tables and secrets. Two providers in one project write their `issuer` and `keys_secret` out, or both would get the same defaults, and each keeps its people in tables of its own: EMEA has `maya` and `noor` (`idp/seeds/emea_person.yaml`), America `omar`, all with the password `demo`, as in Keycloak. An account at one still says nothing about the other. The providers keep everything in memory and start from the seeds each time.

Their admin desk, `idp/api/admin.yaml`, is on http://127.0.0.1:8307/admin (`emea_people`, `america_people`), as in [01](../01-sign-in/README.md#provider).

A person is made at their first sign-in at whichever provider: after switching providers, run `./seed.sh` with the app stopped, or each person is there twice.

## Tests

With the app running, set up as in [01](../01-sign-in/README.md#tests), run `pytest tests`. They put the equipment back and remove the people they added. With another provider, run them with the same `PROVIDER`.
