# vantage-oidc

Small examples of OpenID Connect sign-in, built with Vantage.

The provider in `provider/` is Keycloak, for demo use only: development mode, plain http, published passwords.

When you deploy an app of your own, it can [sign in without a client secret](docs/no-client-secret.md).

## Examples

- [01-sign-in](examples/01-sign-in/README.md): invited people sign in and see the team's tools.
- [02-groups](examples/02-groups/README.md): the provider's groups decide who gets in and which shifts each person sees.
- [03-roles](examples/03-roles/README.md): roles given at the provider decide who sees a column and who may run an action.
- [04-logout](examples/04-logout/README.md): the four ways a session ends, on a shared hospital console.
- [05-token-relay](examples/05-token-relay/README.md): a portal passes the customer's access token on to another app's API.
- [06-mcp](examples/06-mcp/README.md): library members use the app from their own AI agent, signed in as themselves.
- [07-two-sso-providers](examples/07-two-sso-providers/README.md): two branches, each with its own SSO provider, and everyone sees their own branch's equipment.
- [08-one-time-code](examples/08-one-time-code/README.md): a family safe that opens only for someone who signed in with a one-time code.
