# Token relay

Fairwater Energy's portal signs customers in and shows their meters. The meters are in another app, the Meter API, with its own database. The portal sends the signed-in person's own access token with each request, which is called token relay. The API checks the token itself and decides whose meters to send. The portal has no say in it.

**Each customer gets their own meters**

![Maya's and Omar's portals side by side, each listing different meters.](../../docs/screenshots/05-two-customers.png)

**The API can't be read without a token**

![A terminal where curl asks the Meter API for /meters without a token and gets 401.](../../docs/screenshots/05-straight-to-the-api.png)

## Run it

As in [01](../01-sign-in/README.md). The first line is only needed if Keycloak runs from an earlier checkout:

```sh
docker compose -f ../../provider/compose.yaml down
./start.sh
```

This runs two apps: the portal at http://energy.localhost:8105 and the Meter API at http://127.0.0.1:8115. When one stops, so does the other. One `./seed.sh` rebuilds both databases.

## Try it

- Sign in as `maya` and see two meters. `omar` has two others.
- Sign in as `noor`, who isn't a customer. The API answers 401, and the page says it couldn't get your meters.
- Ask the API yourself, with no token: `curl -i http://127.0.0.1:8115/meters` gives 401.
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
  fields:
    person_id: {}
    access_token: { secret: true }         # for datasource/meters.yaml; no page can read it
```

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
        audience: "${profile.meters_audience}"   # METERS_AUDIENCE in start.sh: issued for this API,
                                                 # not for another one
        resolve: caller
```

With Keycloak, `METERS_AUDIENCE` is `meters`.

It answers 401 to a request with no token, a changed token, an ID token or a token issued for another API.

`action/caller.yaml` finds the customer by the token's `iss` and `sub`:

```rhai
let id = session.find_identity(args.claims);     // by the customer's `iss` and `sub`
if id == () { fail("not a customer"); }
#{ customer_id: id }
```

`table/meter.yaml` limits every read to that customer:

```yaml
invariants:
  customer_id:   # on every read: a customer sees their own meters
    script: table.where("customer_id", session.customer_id);
```

In `provider/realm/vantage-oidc.json`, the `energy-portal` client has an audience mapper that puts `meters` in the access token's `aud`. Without it the API refuses the token.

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

- The start logs a warning that asks for `offline_access`. Ignore it here: Keycloak gives a refresh token without it. Some other providers need it. The tokens it gets you outlive the sign-in at the provider.
- The session table holds the tokens as they are, so protect that database.

The standards: [RFC 6750](https://www.rfc-editor.org/rfc/rfc6750) (bearer tokens) and [RFC 9068](https://www.rfc-editor.org/rfc/rfc9068) (JWT access tokens).

## Before you deploy

- Serve the API over https or on a private network. Whoever has an access token can use it until it runs out.
- Set the audience at your provider.
- Set `auth_rate_limit` in the API for the number of people behind the portal: they all come from its one address, and refusals of some can make the others wait.

## Provider

`./start.sh` uses Keycloak. To use Vantage's own identity provider instead, run `PROVIDER=idp ./start.sh` or `PROVIDER=idp-mock ./start.sh`, and open http://127.0.0.1:8105. See the [top README](../../README.md#provider). What differs:

- Vantage's provider writes the client a token is for into `aud`, here the portal's `energy-portal`. It has no audience mapper. So `METERS_AUDIENCE` is `energy-portal`: the API still refuses a token made for another app, but it takes any access token made for the portal. For a token made for the API itself, the portal would have to ask for it with `resource` (RFC 8707), which needs a client with the API's address and a grant that lets the portal ask.
- The customers' accounts are at the provider, so `seed.sh` links them to the one `PROVIDER` names. `start.sh` seeds again when you change it.

## Tests

With both apps running, set up as in [01](../01-sign-in/README.md#tests), run `pytest tests`. With another provider, run them with the same `PROVIDER`.
