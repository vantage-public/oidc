# MCP

A public library lets its members use it from their own AI agent, as themselves, with no API key. The app has no web page: members reach it over MCP, here from Claude Code.

**Maya asks what they have on loan, and renews**

![Claude Code lists Maya's loans, renews one and explains why the other was refused.](../../docs/screenshots/06-ask-claude.png)

**The provider asks before the agent gets in**

![The provider asking Maya whether the library agent may see and renew their loans.](../../docs/screenshots/06-allow-the-agent.png)

## Run it

As in [01](../01-sign-in/README.md). The first line is only needed if Keycloak runs from an earlier checkout:

```sh
docker compose -f ../../provider/compose.yaml down
./start.sh
```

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

To be somebody else, run `claude mcp logout library`, sign out at the [provider](http://localhost:8180/realms/vantage-oidc/account) and log in again. `claude mcp remove library` cleans up.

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
        resolve: member
```

The API's list and action become the tools `list_loans` and `renew`. The agent goes by the action's `description:` in `action/renew.yaml`. `reserved` isn't one of the API's columns, so the agent learns of a waiting reader from the refusal.

`mcp:` with `token: access` is also how the agent finds the sign-in. The 401 from `/mcp` names `/.well-known/oauth-protected-resource/mcp`, and that document names the provider. Vantage serves both.

`action/member.yaml` finds the member, as `caller` does in [05](../05-token-relay/README.md):

```yaml
# Runs for a token that passed every check: whose library card is it?
kind: script
params: { claims: { type: json } }
body: |
  let id = session.find_identity(args.claims);
  if id == () { fail("You need a library card. Ask for one at the desk."); }   // the agent gets a 403
  #{ member_id: id }
```

The rule in `table/loan.yaml` holds for both tools, so an agent can't renew another member's loan by its id:

```yaml
invariants:
  member_id:   # a member's agent reaches that member's loans, to read or to renew
    script: table.where("member_id", session.member_id);
```

In `provider/realm/vantage-oidc.json`, `library-agent` is a public client: it runs on the member's computer, so it has no secret. It uses PKCE, asks for consent, and has an audience mapper like the one in 05 that puts the MCP address in `aud`. A token made for another app is refused.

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
- Your provider must let you choose the audience of its access tokens. Google can't, so it needs a provider such as Keycloak in front.

## Provider

`./start.sh` uses Keycloak. To use Vantage's own identity provider instead, run `PROVIDER=idp ./start.sh` or `PROVIDER=idp-mock ./start.sh`. See the [top README](../../README.md#provider). What differs:

- With `idp`, the agent asks for the library with `resource`, as with Keycloak, and gets a token whose `aud` is the MCP address. The client `library` in `provider/idp/seeds/seed.sql` has that address, and a grant lets `library-agent` ask for it. 01's client has no such grant, so the provider refuses it before anyone signs in.
- There is no consent page. "Continue as Maya Lind" stands in its place, naming `library-agent`.
- An `idp-mock` refuses `resource`, so an agent that sends it, as Claude Code does, can't sign in there. The tests' agent leaves it out, and `MCP_AUDIENCE` is `library-agent`, the agent's client.
- The members' accounts are at the provider, so `seed.sh` links them to the one `PROVIDER` names. `start.sh` seeds again when you change it.

## Tests

With the app running, set up as in [01](../01-sign-in/README.md#tests), run `pytest tests`. They put the due dates back. They also agree to the provider's question for `maya` and `noor`, so to see it again, take Keycloak down first. With another provider, run them with the same `PROVIDER`.
