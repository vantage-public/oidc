# SAML

The team wiki is old. It can't do OpenID Connect, only SAML 2.0, and nobody wants to rewrite it. The staff handbook is the same. Both sign people in through the same provider as the new apps, with the same people and the same grants. Maya is an editor in the wiki, Omar only reads it. Each service knows a person by an opaque NameID of its own, so the wiki and the handbook can't match their users up behind the provider's back.

The two services are one small Python program (`sp/app.py`), run twice with different settings. They check the provider's signatures with `signxml`.

## Run it

You need a Python with `httpx` and `signxml`.

```sh
PYTHON=/path/to/python ./start.sh                  # Keycloak
PROVIDER=idp PYTHON=/path/to/python ./start.sh     # Vantage's provider
```

It starts the provider, the wiki at http://127.0.0.1:8115 and the handbook at http://127.0.0.1:8116.

## Try it

- Open http://127.0.0.1:8115 and sign in as `maya`: "you may edit pages", with her NameID below.
- Open http://127.0.0.1:8116: one click signs her in, as the provider still has her session. The NameID is a different one.
- In another browser, sign in to the wiki as `omar`: "you may read pages".
- `curl http://127.0.0.1:8191/saml/metadata` (or Keycloak's `/realms/vantage-oidc/protocol/saml/descriptor`) is what each service reads at its start. `curl http://127.0.0.1:8115/saml/metadata` is the wiki's own.

## How it's built

**The services.** `/saml/login` makes an AuthnRequest and sends the browser to the provider's `SingleSignOnService`, by the Redirect binding (deflated, in the query) or, with `?binding=post`, by the POST binding (a form the page posts). The request asks for a `persistent` NameID and names the service's ACS, `/saml/acs`. Its `ID` goes in a short-lived cookie, which ties the answer to this browser.

The provider answers with a page that posts a `SAMLResponse` to the ACS. `/saml/acs` takes it only when:

- the Response's own signature checks against a certificate from the provider's metadata. Only the signed XML is read after that (`verified_response`);
- it is for this ACS (`Destination`, `Recipient`), answers a request this browser made (`InResponseTo`, the cookie, `secrets.compare_digest`), and is used once;
- the status is `Success`, the assertion is the provider's (`Issuer`), for this service (`Audience`), and valid now (`NotBefore`, `NotOnOrAfter`, a minute's leeway).

Then it keeps the NameID, `email`, the name and `roles` in a session: 8 hours at most, 30 minutes unused. `editor` may edit pages.

**Vantage's provider.** `saml: {}` in `provider/idp/api/vantage_oidc.yaml` turns SAML on at `http://127.0.0.1:8191/saml`. A service is a client row with `saml_entity_id` and `saml_acs_url` (`provider/idp/seeds/seed.sql`). Its grants are rows like any client's: `g-wiki-maya` gives Maya `editor`, `g-wiki-omar` gives Omar `reader`, and anyone else is a `member` (`lib/realm.rhai`). The assertion carries `email`, `name`, `roles` and `groups`.

**Keycloak.** Each service is a SAML client in `provider/realm/vantage-oidc.json`, named by its entity id. Keycloak signs the Response and the Assertion, sends a persistent NameID (`G-…`), and maps `email`, `givenName`, `surname` and the client's roles. The clients have no default client scopes, so Keycloak's own `Role` attribute doesn't take the place of `roles`. The wiki's roles are client roles, given to Maya and Omar.

## What the framework does

- Serves the metadata: entity id, the two bindings, the signing certificate.
- Takes an AuthnRequest only from a known service provider whose ACS URL it matches. Anything else gets the error page, and nothing is posted anywhere.
- Signs people in as for OIDC: the same upstream, session, grants and policy.
- Signs both the Response and the Assertion (RSA-SHA256, exclusive c14n), for the ACS, the audience and `InResponseTo` of that request, valid for five minutes.
- Makes the NameID pairwise: a hash of the person, the service and a salt. It is stable, and different at each service.

The standards: [SAML 2.0 Core, Bindings and Profiles](https://docs.oasis-open.org/security/saml/v2.0/).

## What stays yours

The services' checks (`check` and `verified_response` in `sp/app.py`), what each role may do, and which grants the wiki's people have.

## Good to know

- The answer is a POST from the provider's address. A `SameSite=Lax` cookie doesn't come with a cross-site POST, so the login cookie is `SameSite=None; Secure`, on path `/saml/acs` only, and lives 10 minutes. Locally, that works only in a browser that keeps `Secure` cookies on `http://127.0.0.1`. One that doesn't says "this sign-in wasn't started in this browser". A deployment is on https anyway. The tests' browser sends the cookie over http.
- A changed Response (`reader` made `editor`) fails the signature. A Response used twice, posted to the other service, or posted in another browser (login CSRF) is refused.
- With Vantage's provider, Maya's NameIDs change when the provider restarts, and so does its signing certificate: everything is kept in memory here (C31). Restart the services after the provider.
- At Keycloak the handbook sends no roles: Maya has none there. At Vantage's provider, she is a `member`.
- No Single Logout and no IdP-initiated sign-in. Vantage's provider has neither.

## Before you deploy

- Serve the services over https, and point `IDP_METADATA` at the provider's https address.
- Re-read the metadata on a schedule, so a new signing certificate is picked up.
- Keep the provider's tables in a store that survives restarts, or the NameIDs change (C31).
- Keep the sessions somewhere other than memory.

## Provider

| test | keycloak | idp | idp-mock |
|---|---|---|---|
| all 9 | ✓ | ✓ | skip (C30) |

An `idp-mock` has no SAML (C30), and `start.sh` refuses it.

## Tests

With the services running, set up as in [01](../01-sign-in/README.md#tests) with `signxml` as well, run `pytest tests` with the same `PROVIDER`.

## Reset

Restart the services: their sessions are in memory.
