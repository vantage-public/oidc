# MCP

A public library lets its members use it from their own AI agent, as themselves, with no API key. The app has no web page: members reach it over MCP, here from Claude Code.

**Maya asks what they have on loan, and renews**

![Claude Code lists Maya's loans, renews one and explains why the other was refused.](../../docs/screenshots/06-ask-claude.png)

**The provider asks before the agent gets in**

![The provider asking Maya whether the library agent may see and renew their loans.](../../docs/screenshots/06-allow-the-agent.png)

## Run it

As in [01](../01-sign-in/README.md):

```sh
./start.sh
```

It imports this example's realm, `keycloak/realm.json` (realm `06-mcp`), the first time.

Then add the library to Claude Code and sign in:

```sh
claude mcp add --transport http --client-id library-agent --callback-port 8126 library http://127.0.0.1:8106/mcp
claude mcp login library
```

The browser opens. The member signs in and agrees, once, to "See and renew your library loans".

## Try it

- Sign in as `maya` and ask "What do I have on loan from the library?"
- Then ask "Renew the two that are due first." One is renewed. The other is refused because someone is waiting for it, and Claude passes on the reason.
- `omar` has one other book.
- `noor` has no library card and gets a 403 that says so. Claude Code only shows "Needs authentication"; the reason is in the server's log.

To be somebody else, run `claude mcp logout library`, sign out at the [provider](http://localhost:8180/realms/06-mcp/account) and log in again. `claude mcp remove library` cleans up.

## How it's built

`application.yaml` has no `oidc_provider:`. The app signs nobody in: the agent does that, and brings the token.

`api/library.yaml` is the whole interface:

```yaml
mcp: { mount: main }       # http://127.0.0.1:8106/mcp
entities:
  - name: loans            # the tool list_loans
    observe: loan
    params: { columns: [id, title, author, due_on], default_sort: due_on }
    methods: [list]
actions: [renew]           # the tool renew
auth:
  oidc:
    token: access
    trust:
      - issuer: "${profile.issuer}"        # ISSUER in start.sh; agents are told to sign in there
        audience: "${profile.mcp_audience}"   # MCP_AUDIENCE in start.sh: only tokens made for this
                                              # address (MCP_URL)
```

The API's list and action become the tools `list_loans` and `renew`. The agent goes by the action's `description:` in `action/renew.yaml`. `reserved` isn't one of the API's columns, so the agent learns of a waiting reader from the refusal.

`mcp:` with `token: access` is also how the agent finds the sign-in. The 401 from `/mcp` names `/.well-known/oauth-protected-resource/mcp`, and that document names the provider. Vantage serves both.

There is no script that finds the member. As in [05](../05-token-relay/README.md#how-its-built), each member's account at the provider is a row in `table/auth_method.yaml`, which `seed.sh` writes for the provider `PROVIDER` names. `application.yaml`:

```yaml
session:
  identity: member
  methods: auth_method
  fields:
    member_id: { from: person.id }
  hook:
    first_sign_in: |
      #{ refuse: "You need a library card. Ask for one at the desk." }
```

A token whose account has no row runs `first_sign_in`, which refuses it with those words: the agent gets a 403 that says so.

The rule in `table/loan.yaml` holds for both tools, so an agent can't renew another member's loan by its id:

```yaml
invariants:
  member_id:   # a member's agent reaches that member's loans, to read or to renew
    script: table.where("member_id", session.member_id);
```

In `keycloak/realm.json`, `library-agent` is a public client: it runs on the member's computer, so it has no secret. It uses PKCE, asks for consent, and has an audience mapper like the one in 05 that puts the MCP address in `aud`. A token made for another app is refused.

## Good to know

- The access token lasts 2 minutes. Claude Code renews it itself. After 30 minutes without use, the member signs in again.
- End Maya's sign-in at the provider, and a token their agent already has still works for up to 3 minutes: the 2 of the token, and one because clocks differ. Take away their library card, and it can work for up to 2. The logout in [04](../04-logout/README.md) doesn't reach the token, because the agent has no session in the app.
- To refuse such a token at once, the app has to ask the provider about it on every request. Vantage can do that with `auth: bearer:` and an action of your own, which must also check that the token was made for this app. But then each request waits for the provider, and agents aren't told where to sign in. A short-lived token is usually enough.
- Here every agent uses one fixed client id, so the member has to be given it. A provider can also let agents register themselves.
- A refusal is logged with the member's account. So `renew` doesn't name the book in it: what someone reads is private.

The standards: [MCP authorization](https://modelcontextprotocol.io/specification/draft/basic/authorization) and [RFC 9728](https://www.rfc-editor.org/rfc/rfc9728) (protected resource metadata).

## Before you deploy

- Serve the app over https. Set `MCP_URL` and the audience at your provider to the public address.
- Behind a proxy, set `trust_forwarded` in `api/library.yaml`. Without it all members share the proxy's address, and one agent that keeps being refused can make the others wait.
- If you deploy `idp/` too, leave out `idp/api/admin.yaml`: it is a test fixture, and its published token lets anyone read everyone's row.
- Your provider must let you choose the audience of its access tokens. Google can't, so it needs a provider such as Keycloak in front.

## Provider

`./start.sh` uses Keycloak. To use Vantage's own identity provider instead:

```sh
PROVIDER=idp IDP_SERVER=/path/to/enterprise/vantage-server ./start.sh
```

It serves this example's provider, `idp/`, at http://127.0.0.1:8206. `idp/api/idp.yaml`:

```yaml
kind: idp
idp:
  tables: { people: person, methods: auth_method }
  apps:
    library-agent:
      redirect_uris:
        - http://localhost:8126/callback
        - http://127.0.0.1:8126/callback
      audience: [http://127.0.0.1:8106/mcp]
      lifetimes: { access: 120 }
    reading-list:
      redirect_uris: [http://127.0.0.1:8127/callback]
  methods:
    password: { type: password }
  hook:
    allow: |
      if resource != app.id && !app.audience.contains(resource) { return false; }
      if app.id == "library-agent" && grant == "authorization_code" {
        return confirm("See and renew your library loans");
      }
      true
```

- `library-agent` has no `client_secret`, so it is a public app and must use PKCE.
- The agent asks for the library with `resource` (RFC 8707). The provider takes it because it is in the app's `audience:`, and writes it into the token's `aud`. Keycloak ignores `resource` and adds the same address with its audience mapper, so both issue the same token, and `MCP_AUDIENCE` is the MCP address on both.
- Without an `allow` hook, a `resource` must be in the app's `audience:`. With one, the hook decides resources too, so its first line keeps that rule. `reading-list`, another app of the same provider, gets no token for the library: the tests check it.
- The question comes from `confirm(text)` in the `allow` hook. Keycloak asks it once and remembers the answer; this provider asks on every sign-in. Cancel refuses the agent. The hook asks only when `grant` is `authorization_code`: a refresh can't show a question, so a `confirm` there would refuse it, and the agent could never renew its token. The tests check that it can.

The people and their passwords are in `idp/seeds/`. The provider keeps everything in memory and starts from the seeds each time, so a restart signs everyone out. The members' accounts are at the provider, so `seed.sh` links them to the one `PROVIDER` names, and `start.sh` seeds again when you change it.

## Tests

With the app running, set up as in [01](../01-sign-in/README.md#tests), with the same `PROVIDER`:

```sh
PROVIDER=keycloak pytest tests    # or PROVIDER=idp
```

They put the due dates back. At Keycloak they also agree to the provider's question for `maya` and `noor`, so to see it again, take Keycloak down first.

## Reset

With the app stopped, rebuild the database:

```sh
PROVIDER=keycloak ./seed.sh    # or PROVIDER=idp
```

Forget changes made in Keycloak (every example's realm):

```sh
docker compose -f ../../provider/compose.yaml down
```

The realm comes back on the next `./start.sh`. Unlike the other examples' realms, its people keep their ids, because `keycloak/realm.json` sets them: the seed links the members by those ids.
