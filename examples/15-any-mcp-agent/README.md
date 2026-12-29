# Any MCP agent

At 3 a.m. Maya is on call, and she wants her new AI agent, Night Owl, to read the incident list and acknowledge the one she's taking. Nobody at the company has heard of Night Owl. Nobody registered it at the provider, gave it a client id, or set up a secret. It brings its own: its client id is the URL of a small JSON document it publishes, saying what it is called and where the browser goes back to. The provider fetches that document, and Maya signs in as usual. The admin decides which documents count, by URL.

The on-call desk is a Vantage app with an MCP endpoint. Night Owl is a small Python program (`agent/agent.py`).

## Run it

You need a Python with `httpx`.

```sh
PROVIDER=idp-mock ./start.sh       # the whole sign-in works here
PROVIDER=idp ./start.sh            # Vantage's provider: see "Provider" below
```

It starts the provider and the on-call desk's MCP server at http://127.0.0.1:8118/mcp. Then, in another terminal:

```sh
python3 agent/agent.py --no-resource list        # with PROVIDER=idp-mock
python3 agent/agent.py --no-resource ack inc-42
```

Night Owl serves its document at http://127.0.0.1:8119/client.json while it runs, prints the sign-in address and opens it in the browser.

## Try it

- Run `list` and sign in as `maya`: three incidents, one of them Omar's.
- Run `ack inc-42` as `maya`: the incident is hers. Run it again: "maya is on it already."
- Sign in as `noor`: she isn't on the rota, and the desk answers 403 "You aren't on the on-call rota."
- `curl http://127.0.0.1:8119/client.json` while Night Owl waits for the browser: that document is all the provider knows of it.

## How it's built

**The agent's document.** Night Owl's client id is `http://127.0.0.1:8119/client.json`. The document there says:

```json
{ "client_id": "http://127.0.0.1:8119/client.json", "client_name": "Night Owl",
  "redirect_uris": ["http://127.0.0.1:8119/callback"], "token_endpoint_auth_method": "none" }
```

It is a public client: no secret, and PKCE as for every client here. The provider takes only the redirects the document lists.

**Finding the provider.** The desk's 401 names its protected resource metadata (RFC 9728), which names the provider and the address to ask a token for. The provider's discovery says `client_id_metadata_document_supported` and has a `pushed_authorization_request_endpoint`.

**PAR.** Night Owl posts the whole sign-in request to `/par` (RFC 9126): redirect, scope, state, nonce, the PKCE challenge, and `resource`. The answer is a `request_uri`, good for 60 seconds and once. The browser gets only `/authorize?client_id=…&request_uri=…`, so nothing of the request can be changed on the way. When Maya comes back, Night Owl checks the `state` and `iss` and trades the code with its PKCE verifier.

**`resource`.** RFC 8707: Night Owl asks for a token for `http://127.0.0.1:8118/mcp` only, and the desk (`api/incidents.yaml`) takes only tokens whose `aud` is that address. A token for another app is no good here, and this one is no good elsewhere.

**The full provider** (`provider/idp/api/vantage_oidc.yaml`) takes only the documents it lists:

```yaml
mcp_clients:
  allow: [https://localhost:8119/client.json]
```

Such a client gets tokens only for a `resource`, and may name any app's (`incidents` in `provider/idp/seeds/seed.sql` has the desk's address). Any other URL is refused before anything is fetched.

**The desk.** As in [06](../06-mcp/README.md): `list_incidents` and `acknowledge` are the tools, `action/engineer.yaml` finds the engineer by the token's `iss` and `sub`, and someone not on the rota gets a 403. Which agent brought the token doesn't matter to the desk: the provider decided that.

## What the framework does

- Fetches the document (5 s, at most 64 KiB, no redirects), checks that `client_id` is its own URL, that it is a public client and that each redirect is https or loopback, and keeps it for its `max-age` (60 seconds to a day).
- At `kind: idp`: takes only the exact https URLs of `mcp_clients.allow`, and gives such clients tokens only for a `resource`. At an `idp-mock`: takes any loopback document.
- PAR: the client proved as at `/token`, every check of `/authorize` done when the request is pushed, the `request_uri` used once and only by its client.
- Serves the protected resource metadata, and checks issuer and audience of every token at the desk.

The standards: [Client ID Metadata Document](https://datatracker.ietf.org/doc/draft-ietf-oauth-client-id-metadata-document/), [RFC 9126](https://www.rfc-editor.org/rfc/rfc9126) (PAR), [RFC 8707](https://www.rfc-editor.org/rfc/rfc8707) (`resource`), [MCP authorization](https://modelcontextprotocol.io/specification/draft/basic/authorization).

## What stays yours

Which documents the provider takes (`mcp_clients.allow`), who is on the rota, and what an acknowledgement means.

## Good to know

- The document is fetched again after its `max-age`, at most a day. A changed redirect takes effect then.
- Night Owl keeps its token in memory and signs in again each run. It has no refresh token.
- An agent's name in its document is its own claim. The URL is what the allow list trusts.
- At the idp-mock, the desk takes tokens made for Night Owl, as the mock can't make one for the desk (C7, C37). Another agent would need its own line.

## Before you deploy

- Publish the agent's document at https, and put that exact URL on `mcp_clients.allow`.
- Serve the desk over https, and set `MCP_URL` to its public address.
- Behind a proxy, set `trust_forwarded` in `api/incidents.yaml`.

## Provider

| test | idp-mock | idp | keycloak |
|---|---|---|---|
| sign-in, PAR, redirects, rota, no `resource` | 5 ✓ | skip (C36, C7) | skip (C38) |
| the allow list | skip (no list) | 2 ✓ | skip (C38) |

- `idp-mock` takes any loopback document, so the whole story runs there, without `resource` (C7): `start.sh` points the desk's audience at Night Owl's URL (C37), and the agent needs `--no-resource`.
- `idp` fetches only https documents on its list, and this machine has none it can serve with a trusted certificate (C36). The tests show that Night Owl's http document is refused without a request, and that the listed https address is tried and fails.
- Keycloak: `start.sh` refuses it (C38).

## Tests

With the desk running, set up as in [01](../01-sign-in/README.md#tests), run `pytest tests` with the same `PROVIDER`. They serve Night Owl's document themselves, on port 8119, so stop the agent first. They put the acknowledgements back.

## Reset

`./seed.sh` with the app stopped. The provider keeps Night Owl's document for up to 5 minutes (its `max-age`): restart the provider to make it fetch again.
