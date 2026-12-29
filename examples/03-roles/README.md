# Roles

Bean Street Roastery keeps its stock of green coffee here. Everyone with an account at the provider may enter and sees every coffee. The provider also gives people roles in this app: a `buyer` sees what the coffee costs, and a `roaster` may take bags out of the stock.

**Omar, a buyer, sees what each coffee costs**

![The coffee stock with a cost per kilo on every card](../../docs/screenshots/03-buyer.png)

**Maya, a roaster, takes bags out of the stock**

![The same stock without costs, with a Take a bag button on every card](../../docs/screenshots/03-roaster.png)

## Run it

As in [02](../02-groups/README.md). The first line is only needed if Keycloak runs from an earlier checkout:

```sh
docker compose -f ../../provider/compose.yaml down
./start.sh
```

The app is at http://roastery.localhost:8103.

## Try it

- `noor` has no role. They see the stock, without prices or buttons.
- `omar` is a buyer and sees the cost per kilo.
- `maya` is a roaster and can take a bag. Kayanza Hill has none left, so its button is off.
- Give Maya the `buyer` role too: in the Keycloak console, open their user, then Role mapping. Sign in again and they have both the prices and the buttons. Take the role back before you run the tests.

## How it's built

`action/sign_in.yaml` ends by copying the roles into the session. Someone without a role has no `roles` claim, hence the `?? []`:

```rhai
#{ token: session.create(id, #{ roles: who.roles ?? [] }) }
```

What a role means is written next to the thing it protects. The price is a column, so `table/coffee.yaml` has a rule for it:

```yaml
invariants:
  cost_price:    # only buyers see what the coffee costs
    script: if !session.roles.contains("buyer") { table.remove_column("cost_price"); }
```

For everyone else the table has no such column, in the API and in every script. The page shows a price when the API sends one.

Taking a bag is an action, so `action/take_bag.yaml` says who may run it:

```yaml
kind: script
table: coffee
allow: 'session.roles.contains("roaster")'
# atomic: on SQLite the count is read and written under one lock, so two people can't take the
# same bag. Other databases don't lock what a script reads.
atomic: true
body: |
  let coffee = table("coffee").where("bags", ">", 0).get(row.id);
  if coffee == () { fail("There are no bags of this coffee left."); }
  table("coffee").patch(row.id, #{ bags: coffee.bags - 1 });
  #{ bags: coffee.bags - 1 }
```

The page reads the roles from `/me` and leaves the button out for anyone else. That is only for looks: a request sent without the page gets a 403 from `allow:`. The API offers no other way to change the stock.

The two roles don't know about each other, so someone with both gets both.

In `provider/realm/vantage-oidc.json`, `buyer` and `roaster` are client roles: they belong to this app and mean nothing in 01 or 02. The client sends them as one flat list:

```json
{
  "name": "roles",
  "protocol": "openid-connect",
  "protocolMapper": "oidc-usermodel-client-role-mapper",
  "config": {
    "usermodel.clientRoleMapping.clientId": "roastery",
    "claim.name": "roles",
    "jsonType.label": "String",
    "multivalued": "true",
    "id.token.claim": "true"
  }
}
```

Microsoft Entra ID sends its app roles in a `roles` claim of the same shape.

## Good to know

A role given or taken away counts from the next sign-in, like a group in 02. A role the app doesn't know changes nothing.

## Provider

`./start.sh` uses Keycloak. To use Vantage's own identity provider instead, run `PROVIDER=idp ./start.sh` or `PROVIDER=idp-mock ./start.sh`, and open http://127.0.0.1:8103. See the [top README](../../README.md#provider). What differs:

- Vantage's provider gives a person one role for each app, never two and never none. Noor, who has no role here at Keycloak, gets `member`, which the app doesn't know, so she sees what she sees with Keycloak.
- With `idp`, the role is in the person's grant row for the client `roastery` in `provider/idp/data/directory.db`. An `idp-mock` takes the first of the person's `roles` in its API file.
- Because there is only one role, the test that gives Maya a second role is skipped with both (CONCERNS.md C6).

## Tests

With the app running, set up as in [01](../01-sign-in/README.md#tests), run `pytest tests`. They put the stock and Maya's roles back. With another provider, run them with the same `PROVIDER`.
