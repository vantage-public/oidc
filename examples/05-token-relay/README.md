# Token relay

Fairwater Energy's portal signs customers in and shows their meters. The meters are in another app, the Meter API, with its own database. The portal sends the signed-in person's own access token with each request, which is called token relay. The API checks the token itself and decides whose meters to send. The portal has no say in it.

**Each customer gets their own meters**

![Maya's and Omar's portals side by side, each listing different meters.](../../docs/screenshots/05-two-customers.png)

**The API can't be read without a token**

![A terminal where curl asks the Meter API for /meters without a token and gets 401.](../../docs/screenshots/05-straight-to-the-api.png)

## Run it

As in [01](../01-sign-in/README.md):

```sh
./start.sh
```

It imports this example's realm, `keycloak/realm.json` (realm `05-token-relay`), the first time. This runs two apps: the portal at http://127.0.0.1:8105 and the Meter API at http://127.0.0.1:8155. Both stop with Ctrl-C. One `./seed.sh` rebuilds both databases.

## Try it

- Sign in as `maya` and see two meters. `omar` has two others.
- Sign in as `noor`, who isn't a customer. The API answers 401, and the page says it couldn't get your meters.
- Ask the API yourself, with no token: `curl -i http://127.0.0.1:8155/meters` gives 401.
- Sign in as `maya`, stay on the page for more than 2 minutes and reload. The meters are still there.

## How it's built

The portal is in `portal/`. In `application.yaml` it keeps the access token:

```yaml
oidc_provider:
  issuer: "${profile.issuer}"              # ISSUER in start.sh
  client_id: energy-portal
  client_secret: "${secret.oidc_client}"   # SECRET_OIDC_CLIENT in start.sh
  keep_tokens: true            # keep the person's access token, and renew it in time
session:
  table: session
  identity: person
  methods: auth_method
  fields:
    person_id: {}
    access_token: { secret: true }         # for datasource/meters.yaml; no page can read it
  hook:
    first_sign_in: |
      #{ create: #{ name: proof.name ?? proof.preferred_username } }
```

There is no sign-in script: everyone with an account may enter, as in [03](../03-roles/README.md#how-its-built).

`datasource/meters.yaml` sends it:

```yaml
# The Meter API, called as whoever is signed in.
type: api-client
url: "${profile.meters_url}"               # METERS_URL in start.sh
auth: { type: bearer, token: "${session.access_token}" }
response_key: data
```

The tokens stay in the portal's session table. The page never gets them.

The access token lasts 2 minutes here. When under 60 seconds are left (`refresh_before`), Vantage renews it on the next request, so a page used for longer keeps working.

The Meter API is in `meters/`. It has no client id, no secret and no sign-in page. `api/public.yaml` says which tokens it takes:

```yaml
auth:
  oidc:
    token: access           # an access token, never the ID token of someone's sign-in
    trust:
      - issuer: "${profile.issuer}"        # ISSUER in start.sh
        audience: meters                   # issued for this API, not for another one
```

It answers 401 to a request with no token, a changed token, an ID token or a token issued for another API.

There is no script that finds the customer. `application.yaml` names a table of accounts:

```yaml
session:
  identity: customer
  methods: auth_method
  fields:
    customer_id: { from: person.id }
```

Each row of `auth_method` is one customer's account at the provider: its `kind` is the issuer, its `subject` the issuer and the customer's `sub` there. A trusted token's issuer and `sub` find the row, and the row's `person` is the customer. A token whose account has no row, such as Noor's, gets a 401. The customers' accounts are at the provider, so `seed.sh` writes these rows for the one `PROVIDER` names, and `start.sh` seeds again when you change it.

`table/meter.yaml` limits every read to that customer:

```yaml
invariants:
  customer_id:   # on every read: a customer sees their own meters
    script: table.where("customer_id", session.customer_id);
```

In `keycloak/realm.json`, the `energy-portal` client has an audience mapper that puts `meters` in the access token's `aud`. Without it the API refuses the token.

```json
{
  "name": "meters",
  "protocol": "openid-connect",
  "protocolMapper": "oidc-audience-mapper",
  "config": {
    "included.custom.audience": "meters",
    "access.token.claim": "true",
    "id.token.claim": "false"
  }
}
```

## Good to know

- The start logs a warning that asks for `offline_access`. Ignore it here: Keycloak and Vantage's provider give a refresh token without it (CONCERNS.md C12). Some other providers need it. The tokens it gets you outlive the sign-in at the provider.
- The session table holds the tokens as they are, so protect that database.

The standards: [RFC 6750](https://www.rfc-editor.org/rfc/rfc6750) (bearer tokens) and [RFC 9068](https://www.rfc-editor.org/rfc/rfc9068) (JWT access tokens).

## Before you deploy

- Serve the API over https or on a private network. Whoever has an access token can use it until it runs out.
- Set the audience at your provider.
- If you deploy `idp/` too, leave out `idp/api/admin.yaml`: it is a test fixture, and its published token lets anyone read everyone's row.
- Set `auth_rate_limit` in the API for the number of people behind the portal: they all come from its one address, and refusals of some can make the others wait.

## Provider

`./start.sh` uses Keycloak. To use Vantage's own identity provider instead:

```sh
PROVIDER=idp IDP_SERVER=/path/to/enterprise/vantage-server ./start.sh
```

It serves this example's provider, `idp/`, at http://127.0.0.1:8205. `idp/api/idp.yaml`:

```yaml
kind: idp
idp:
  tables: { people: person, methods: auth_method }
  apps:
    energy-portal:
      client_secret: "${secret.oidc_client}"
      redirect_uris:
        - http://127.0.0.1:8105/callback
        - http://localhost:8105/callback
      audience: [meters]
      lifetimes: { access: 120 }
    bill-viewer:
      redirect_uris: [http://127.0.0.1:8125/callback]
  methods:
    password: { type: password }
```

`audience: [meters]` puts `meters` into the `aud` of the portal's access tokens, as Keycloak's audience mapper does; `meters` is a plain string, with no app of its own. `lifetimes.access` is the portal's own, as Keycloak's per-client lifespan. So the Meter API takes `meters` on both providers. `bill-viewer` is another app of the same provider, in both: the tests check that the Meter API refuses its tokens.

The people and their passwords are in `idp/seeds/`. The provider keeps everything in memory and starts from the seeds each time, so a restart signs everyone out.

## Tests

With both apps running, set up as in [01](../01-sign-in/README.md#tests), with the same `PROVIDER`:

```sh
PROVIDER=keycloak pytest tests    # or PROVIDER=idp
```

## Reset

With the apps stopped, rebuild both databases:

```sh
PROVIDER=keycloak ./seed.sh    # or PROVIDER=idp
```

Forget changes made in Keycloak (every example's realm):

```sh
docker compose -f ../../provider/compose.yaml down
```

The realm comes back on the next `./start.sh`. Unlike the other examples' realms, its people keep their ids, because `keycloak/realm.json` sets them: the Meter API's seed links the customers by those ids.
