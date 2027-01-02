# vantage-oidc

Small examples of OpenID Connect sign-in, built with Vantage.

The providers here are for demo use only: Keycloak in development mode (`provider/compose.yaml`), and Vantage's own, with plain http and published passwords.

When you deploy an app of your own, it can [sign in without a client secret](docs/no-client-secret.md).

## Provider

Every `start.sh` reads `PROVIDER`:

- `keycloak`, the default: Keycloak in Docker, as above, on http://localhost:8180. Each example has its own realm, `keycloak/realm.json`, imported the first time the example starts.
- `idp`: Vantage's own identity provider. Each example has its own, a Vantage project in `idp/`, with only the people and apps that example needs. People sign in there with a password, `demo`, as at Keycloak.

```sh
PROVIDER=idp IDP_SERVER=/path/to/enterprise/vantage-server ./start.sh
```

`idp/` needs a vantage-server built with Vantage Enterprise (`kind: idp`); `IDP_SERVER` names it. The app itself runs on any vantage-server, `VANTAGE_SERVER`. Both default to `vantage-server` on the PATH, and `IDP_SERVER` to `VANTAGE_SERVER`, so one Enterprise build can run both.

Every example brings its own provider, in its own folder: `keycloak/` for Keycloak and `idp/` for Vantage's. There is no shared realm or shared provider project. `provider/` holds only what they share: Keycloak's `compose.yaml`, `provider.sh`, which every `start.sh` sources, and `pages.py`, which every example's tests import.

Ports, for example NN:

| what | port |
|---|---|
| the app | 81NN |
| its provider, with `PROVIDER=idp` (`http://127.0.0.1:82NN` is the issuer) | 82NN |
| the provider's admin desk, where there is one | 83NN |
| a second service of the example (10's payroll API, a second SAML service, a night desk, an agent's document) | 84NN |

Exceptions: 05's Meter API is on 8155, 07's second provider (America) on 8257, 10's workload issuer on 8498 (its payroll API has 8410), and 14's provider on `http://localhost:8214`, because a passkey needs a host name.

The provider stops when `start.sh` does (Ctrl-C); its log is in `provider/run/`. Keycloak keeps running: `docker compose -f provider/compose.yaml down` stops it and forgets every realm and every change. The next `start.sh` imports its realm again.

10, 12, 14 and 15 run only with `PROVIDER=idp`: they have no `keycloak/` folder, their `start.sh` refuses Keycloak, and their tests skip there. Each README says why.

Each example's README says what differs there. What can't work yet is in [CONCERNS.md](CONCERNS.md), and the tests that can't run are skipped with the concern's number. Run the tests with the same `PROVIDER` as the app, as in [01](examples/01-sign-in/README.md#tests).

## Tests

What passed on each provider, as passed/run (skipped ones in brackets):

| example | `PROVIDER=keycloak` | `PROVIDER=idp` |
|---|---|---|
| 01-sign-in | 7/7 | 7/7 |
| 02-groups | 5/5 | 5/5 |
| 03-roles | 5/5 | 5/5 |
| 04-logout | 6/6 | 6/6 |
| 05-token-relay | 4/4 | 4/4 |
| 06-mcp | 6/6 | 6/6 |
| 07-two-sso-providers | 5/5 | 5/5 |
| 08-one-time-code | 4/4 | 3/3 (1 skipped: the pretend phone is Keycloak's) |
| 09-device-code | 5/5 (5 skipped: the device desk and wrong codes are `idp` only) | 10/10 |
| 10-on-behalf-of | IdP only | 10/10 |
| 11-step-up | 9/9 (2 skipped: the provider's own limit needs `authorization_details`, which Keycloak doesn't get; Keycloak doesn't list `mfa`) | 11/11 |
| 12-scim | IdP only | 5/5 |
| 13-saml | 9/9 | 9/9 |
| 14-passkeys | IdP only | 8/8 |
| 15-any-mcp-agent | IdP only | 7/7 |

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
- [12-scim](examples/12-scim/README.md): HR hires a cook, and they can see the kitchen rota. When HR fires them, the rota signs them out within seconds.
- [13-saml](examples/13-saml/README.md): an old wiki and handbook that speak only SAML sign the same people in, with the same grants, and each sees its own NameID for them.
- [14-passkeys](examples/14-passkeys/README.md): the night shift clocks in on a shared kiosk with the passkey on their phone, no name or password. The manager gives newcomers a one-time link to make one.
- [15-any-mcp-agent](examples/15-any-mcp-agent/README.md): an AI agent nobody registered signs in to the on-call desk's MCP server with nothing but the URL of its own metadata document, and pushes its request (PAR).
