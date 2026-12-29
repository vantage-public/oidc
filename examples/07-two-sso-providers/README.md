# Two SSO providers

A company has two branches, EMEA and America, and each has its own SSO provider. This app is the company's equipment cupboard. Staff pick their branch, sign in at its provider, and see and take only what is at that branch.

**The page asks which branch you're at**

![The equipment cupboard asking which branch you're at, with an EMEA and an America button.](../../docs/screenshots/07-choose-a-branch.png)

**Each person sees their own branch**

![Two browser windows side by side, Maya Lind at EMEA and Omar Haddad at America, with different equipment.](../../docs/screenshots/07-own-branch.png)

## Run it

As in [01](../01-sign-in/README.md). The first line is only needed if Keycloak runs from an earlier checkout:

```sh
docker compose -f ../../provider/compose.yaml down
./start.sh
```

The app is at http://equipment.localhost:8107.

## Try it

All passwords are `demo`. EMEA has `maya` and `noor`. America has `omar`. Use a private window for each person, as in [01](../01-sign-in/README.md#try-it).

- Sign in as `noor` at EMEA and take a laptop. `maya` sees that Noor has it.
- Sign in as `omar` at America. The list is America's equipment, without Noor's laptop.
- Try `maya` at America. That provider has no such account, so its sign-in form refuses.
- Open http://equipment.localhost:8107/login, with no branch. The answer is a 400 that names both.

To put the equipment back, stop the app and run `./seed.sh`.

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
    sign_in: [sign_in]
    login: { providers: [emea, america] }   # /login/emea and /login/america
```

Each has its own callback too, `/callback/emea` and `/callback/america`. The page's two buttons are links to the two `/login` addresses.

`action/sign_in.yaml` gets the provider's name in `args.provider` and copies it into the session as the branch:

```yaml
body: |
  let who = session.check_id_token(args.id_token);
  let id = session.find_identity(who);    // by provider and account, never by email
  if id == () {
    id = session.sign_up(#{
      name: who.name ?? who.preferred_username, email: who.email, iss: who.iss, sub: who.sub
    });
  }
  #{ token: session.create(id, #{ branch: args.provider }) }
```

One rule in `table/equipment.yaml` does the rest:

```yaml
invariants:
  branch:        # a person sees and takes only what is at their own branch
    script: table.where("branch", session.branch);
```

With several providers the session table also needs a `provider` column. Vantage fills it in.

Everyone with an account at a branch's provider gets in, so each issuer must be your company's own. To let in only some of them, see [01](../01-sign-in/README.md) (invites) and [02](../02-groups/README.md) (groups).

## Good to know

- Here both providers are one Keycloak with two realms, in `provider/realm/`. In a real company they would be two separate services.
- An API with `login:` accepts only sessions from the providers it lists. Another API in the same app could be for one branch only.
- People are matched by the token's `iss` and `sub`, the provider and the account there, never by email. Each provider decides which emails its accounts carry, so an email from one says nothing about an account at the other. `seeds/schema.sql` makes the pair unique in `person`.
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

## Provider

`./start.sh` uses Keycloak. To use Vantage's own identity provider instead, run `PROVIDER=idp ./start.sh` or `PROVIDER=idp-mock ./start.sh`, and open http://127.0.0.1:8107. See the [top README](../../README.md#provider). What differs:

- The two branches really are two providers, each on its own port: EMEA on 8182 and America on 8183 with `idp-mock`, 8192 and 8193 with `idp`. A Vantage provider's issuer has no path, so the realms can't share one (CONCERNS.md C1).
- With `idp`, each branch's provider signs people in through its own `idp-mock`, and keeps its own people. An account at one still says nothing about the other.

## Tests

With the app running, set up as in [01](../01-sign-in/README.md#tests), run `pytest tests`. They put the equipment back and remove the people they added. With another provider, run them with the same `PROVIDER`.
