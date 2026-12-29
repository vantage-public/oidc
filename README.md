# vantage-oidc

Small examples of OpenID Connect sign-in, built with Vantage.

The provider in `provider/` is Keycloak, for demo use only: development mode, plain http, published passwords.

When you deploy an app of your own, it can [sign in without a client secret](docs/no-client-secret.md).

## Provider

Every `start.sh` reads `PROVIDER`:

- `keycloak`, the default: Keycloak in Docker, as above.
- `idp-mock`: Vantage's mock identity provider. There are no passwords: you pick a person from a list. The people are in `provider/idp-mock/api/`, one file for each realm.
- `idp`: Vantage's own identity provider. People, clients and grants are in tables, seeded from `provider/idp/seeds/seed.sql`. It signs people in through an `idp-mock` next to it, so you still pick a person, then press "Continue as".

```sh
PROVIDER=idp VANTAGE_SERVER=/path/to/enterprise/vantage-server ./start.sh
```

Both need a vantage-server built with Vantage Enterprise (`--all-features`). Each realm runs as its own vantage-server on its own port: the mocks on 8181 to 8185, the IdPs on 8191 to 8195. The IdP of realm `vantage-oidc` also serves 09's device desk, on 8199. Realm `kiosk` (14) is on `localhost:8195`, for passkeys, and its IdP also serves the night desk, on 8196. They keep running after the app stops. Stop them with `../../provider/stop.sh`. Their logs are in `provider/run/`.

With either one, the apps are at `http://127.0.0.1:<port>`, not `*.localhost`: the provider takes only loopback addresses for redirects, and `*.localhost` doesn't count. The clients have no secret at the provider. The app still sends one, and the provider ignores it.

Each example's README says what differs there. What can't work yet is in [CONCERNS.md](CONCERNS.md), and the tests that can't run are skipped with the concern's number. Run the tests with the same `PROVIDER` as the app.

## Examples

- [01-sign-in](examples/01-sign-in/README.md): invited people sign in and see the team's tools.
- [02-groups](examples/02-groups/README.md): the provider's groups decide who gets in and which shifts each person sees.
- [03-roles](examples/03-roles/README.md): roles given at the provider decide who sees a column and who may run an action.
- [04-logout](examples/04-logout/README.md): the four ways a session ends, on a shared hospital console.
- [05-token-relay](examples/05-token-relay/README.md): a portal passes the customer's access token on to another app's API.
- [06-mcp](examples/06-mcp/README.md): library members use the app from their own AI agent, signed in as themselves.
- [07-two-sso-providers](examples/07-two-sso-providers/README.md): two branches, each with its own SSO provider, and everyone sees their own branch's equipment.
- [08-one-time-code](examples/08-one-time-code/README.md): a family safe that opens only for someone who signed in with a one-time code.
- [09-device-code](examples/09-device-code/README.md): a label printer with no keyboard signs in with a code a picker approves on their phone, and a supervisor can forget it.
- [10-on-behalf-of](examples/10-on-behalf-of/README.md): an expense app asks payroll to pay an employee back, acting for them, and a nightly job reads payroll as itself. Neither app has a secret.
- [11-step-up](examples/11-step-up/README.md): anyone in finance approves payouts, but one over 10,000 sends them back to the provider to sign in again, with a code from their phone where the provider can tell.
- [12-scim](examples/12-scim/README.md): HR hires a cook, and they can see the kitchen rota. When HR fires them, the rota signs them out within a second.
- [13-saml](examples/13-saml/README.md): an old wiki and handbook that speak only SAML sign the same people in, with the same grants, and each sees its own NameID for them.
- [14-passkeys](examples/14-passkeys/README.md): the night shift clocks in on a shared kiosk with the passkey on their phone, no name or password. The manager gives newcomers a one-time link to make one.
- [15-any-mcp-agent](examples/15-any-mcp-agent/README.md): an AI agent nobody registered signs in to the on-call desk's MCP server with nothing but the URL of its own metadata document, and pushes its request (PAR).
