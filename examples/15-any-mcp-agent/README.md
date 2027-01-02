# Any MCP agent

At 3 a.m. Maya is on call, and she wants her new AI agent, Night Owl, to read the incident list and acknowledge the one she's taking. Nobody at the company has heard of Night Owl. Nobody registered it at the provider, gave it a client id, or set up a secret. It brings its own: its client id is the URL of a small JSON document it publishes, saying what it is called and where the browser goes back to. The provider fetches that document, and Maya signs in as usual. The admin decides which documents count, by URL, and what their tokens may open.

The on-call desk is a Vantage app with an MCP endpoint. Night Owl is a small Python program (`agent/agent.py`).

## Run it

You need `sqlite3`, an Enterprise `vantage-server` for the provider, and a Python with `httpx`. Only Vantage's own provider runs this example: see [Provider](#provider).

```sh
PROVIDER=idp IDP_SERVER=/path/to/enterprise/vantage-server ./start.sh
```

It starts the provider, `idp/`, at http://127.0.0.1:8215, and the on-call desk's MCP server at http://127.0.0.1:8115/mcp. Then, in another terminal:

```sh
python3 agent/agent.py list
python3 agent/agent.py ack inc-42
```

Night Owl serves its document at http://127.0.0.1:8415/client.json while it runs, prints the sign-in address and opens it in the browser.

## Try it

- Run `list` and sign in as `maya` with `demo`: three incidents, one of them Omar's.
- Run `ack inc-42` as `maya`: the incident is hers. Run it again: "maya is on it already."
- Sign in as `noor`: she has an account at the provider, but isn't on the rota, and the desk answers 403 "You aren't on the on-call rota."
- `curl http://127.0.0.1:8415/client.json` while Night Owl waits for the browser: that document is all the provider knows of it.

## How it's built

**The agent's document.** Night Owl's client id is `http://127.0.0.1:8415/client.json`. The document there says:

```json
{ "client_id": "http://127.0.0.1:8415/client.json", "client_name": "Night Owl",
  "redirect_uris": ["http://127.0.0.1:8415/callback"], "token_endpoint_auth_method": "none" }
```

It is a public client: no secret, and PKCE as for every client here. The provider takes only the redirects the document lists.

**The provider** (`idp/api/idp.yaml`) takes the documents that are keys under `apps`, and fetches nothing else:

```yaml
kind: idp
idp:
  tables: { people: person, methods: auth_method }
  apps:
    "http://127.0.0.1:8415/client.json":
      document: true
      audience: [http://127.0.0.1:8115/mcp]
  methods:
    password: { type: password }
```

Such an app gets tokens only for a `resource`, and only one in its `audience`: Night Owl's open the desk and nothing else. A loopback `http://` document is taken because the provider's own issuer is on loopback; a provider on a real host name takes only `https://` documents.

**Finding the provider.** The desk's 401 names its protected resource metadata (RFC 9728), which names the provider and the address to ask a token for. The provider's discovery says `client_id_metadata_document_supported` and has a `pushed_authorization_request_endpoint`.

**PAR.** Night Owl posts the whole sign-in request to `/par` (RFC 9126): redirect, scope, state, nonce, the PKCE challenge, and `resource`. The answer is a `request_uri`, good for 60 seconds and once. The browser gets only `/authorize?client_id=…&request_uri=…`, so nothing of the request can be changed on the way. When Maya comes back, Night Owl checks the `state` and `iss` and trades the code with its PKCE verifier.

**`resource`.** RFC 8707: Night Owl asks for a token for `http://127.0.0.1:8115/mcp` only, and the desk (`api/incidents.yaml`) takes only tokens whose `aud` is that address. A token for another app is no good here, and this one is no good elsewhere.

**The desk.** As in [06](../06-mcp/README.md): `list_incidents` and `acknowledge` are the tools. It trusts the provider's tokens for its address and finds the engineer through `session.methods` (`application.yaml`): one `auth_method` row per engineer, `kind` the provider's issuer and `subject` `<iss>|<sub>` (`seeds/seed.sql`). A token whose account has no row is refused by the `first_sign_in` hook, in its words:

```yaml
session:
  identity: engineer
  methods: auth_method
  fields:
    engineer_id: { from: person.id }
  hook:
    first_sign_in: |
      #{ refuse: "You aren't on the on-call rota." }
```

Which agent brought the token doesn't matter to the desk: the provider decided that.

## What the framework does

- Fetches only documents that are keys under `idp.apps` (5 s, at most 64 KiB, no redirects), checks that `client_id` is its own URL, that it is a public client and that each redirect is https or loopback, and keeps it for its `max-age`.
- Gives such clients tokens only for a `resource` in their `audience`.
- PAR: every check of `/authorize` done when the request is pushed, the `request_uri` used once and only by its client.
- Serves the protected resource metadata, checks issuer and audience of every token at the desk, and seats the engineer through `session.methods`.

The standards: [Client ID Metadata Document](https://datatracker.ietf.org/doc/draft-ietf-oauth-client-id-metadata-document/), [RFC 9126](https://www.rfc-editor.org/rfc/rfc9126) (PAR), [RFC 8707](https://www.rfc-editor.org/rfc/rfc8707) (`resource`), [MCP authorization](https://modelcontextprotocol.io/specification/draft/basic/authorization).

## What stays yours

Which documents the provider takes and what their tokens open (`idp.apps`), who is on the rota (`auth_method`), and what an acknowledgement means.

## Good to know

- The document is fetched again after its `max-age`. A changed redirect takes effect then.
- Night Owl keeps its token in memory and signs in again each run. It has no refresh token.
- An agent's name in its document is its own claim. The URL is what the provider trusts.
- Each agent is one key under `apps`: "any agent under this host" isn't covered. An apps table (`idp.tables.apps`) can add them as rows instead.

## Before you deploy

- Publish the agent's document at https, and make that exact URL the key under `apps`.
- Serve the desk over https, and set `MCP_URL` to its public address.
- Behind a proxy, set `trust_forwarded` in `api/incidents.yaml`.
- If you deploy `idp/` too, leave out `idp/api/admin.yaml`: it is a test fixture, and its published token lets anyone read everyone's email.

## Provider

Only `PROVIDER=idp`: there is no `keycloak/realm.json`, so `start.sh` refuses Keycloak and the tests skip there (C38). Keycloak 26.8.4, the one in `../../provider/compose.yaml`, has Client ID Metadata Documents only as an experimental feature (`cimd`), off by default, and `resource` likewise (`resource-indicators`). Trying them needs `--features=cimd,resource-indicators` on its command line.

## Tests

With the desk running, set up as in [01](../01-sign-in/README.md#tests), run `PROVIDER=idp pytest tests`. They serve Night Owl's document themselves, on port 8415, so stop the agent first. They put the acknowledgements back.

## Reset

`./seed.sh` with the desk stopped. Restart `./start.sh` to make the provider fetch the document again: it keeps it in memory for up to 5 minutes (its `max-age`).
