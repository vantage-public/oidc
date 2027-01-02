# Roles

Bean Street Roastery keeps its stock of green coffee here. Everyone with an account at the provider may enter and sees every coffee. The provider also gives people roles in this app: a `buyer` sees what the coffee costs, and a `roaster` may take bags out of the stock.

**Omar, a buyer, sees what each coffee costs**

![The coffee stock with a cost per kilo on every card](../../docs/screenshots/03-buyer.png)

**Maya, a roaster, takes bags out of the stock**

![The same stock without costs, with a Take a bag button on every card](../../docs/screenshots/03-roaster.png)

## Run it

As in [02](../02-groups/README.md):

```sh
./start.sh
```

It imports this example's realm, `keycloak/realm.json` (realm `03-roles`), the first time. The app is at http://127.0.0.1:8103.

## Try it

- `noor` has no role. They see the stock, without prices or buttons.
- `omar` is a buyer and sees the cost per kilo.
- `maya` is a roaster and can take a bag. Kayanza Hill has none left, so its button is off.
- Give Maya the `buyer` role too: in the [Keycloak console](http://localhost:8180/admin) (`admin` / `demo-admin`, realm `03-roles`), open their user, then Role mapping. Sign in again and they have both the prices and the buttons. Take the role back before you run the tests.

## How it's built

There is no sign-in script. `application.yaml` copies the roles into the session at each sign-in:

```yaml
session:
  table: session
  identity: person
  methods: auth_method
  fields:
    person_id: {}
    roles: { list: true, from: proof.roles }
  hook:
    first_sign_in: |
      #{ create: #{ name: proof.name ?? proof.preferred_username } }
```

`proof` is the provider's ID token. Someone without a role has no `roles` claim, and a missing claim fills a list field with `[]`. Everyone with an account may enter: `first_sign_in` makes a `person` row at the first sign-in, and Vantage adds a row to `table/auth_method.yaml` that finds them again from then on, as in [02](../02-groups/README.md#how-its-built).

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

In `keycloak/realm.json`, `buyer` and `roaster` are client roles: they belong to this app and mean nothing in 01 or 02. The client sends them as one flat list:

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

## Before you deploy

- As in [01](../01-sign-in/README.md#before-you-deploy), with the client `roastery`, its roles and its role mapper at your provider.
- If you deploy `idp/` too, leave out `idp/api/admin.yaml`: it is a test fixture, and its published token lets anyone give anyone any role.

## Provider

`./start.sh` uses Keycloak. To use Vantage's own identity provider instead:

```sh
PROVIDER=idp IDP_SERVER=/path/to/enterprise/vantage-server ./start.sh
```

It serves this example's provider, `idp/`, at http://127.0.0.1:8203. `idp/api/idp.yaml`:

```yaml
kind: idp
idp:
  tables: { people: person, methods: auth_method }
  apps:
    roastery:
      client_secret: "${secret.oidc_client}"
      redirect_uris: [http://127.0.0.1:8103/callback, http://localhost:8103/callback]
  methods:
    password: { type: password }
  hook:
    claims: |
      #{ roles: person.roles }
```

Each person's roles are a list column of `idp/table/person.yaml`, seeded in `idp/seeds/person.yaml`: maya `[roaster]`, omar `[buyer]`, noor `[]`. The `claims` hook sends them as `roles`, as Keycloak's client-role mapper does, so Maya can hold both roles and Noor has none on both providers. Roles for several apps, kept as rows, would be a grants table (`tables.grants`).

To give someone a role there, change their `roles` on the provider's admin desk, `idp/api/admin.yaml` on http://127.0.0.1:8303/admin, as the tests do:

```sh
curl -X PATCH -H 'Authorization: Bearer demo-only-admin-token-never-reuse' \
  -H 'Content-Type: application/json' -d '{"roles": ["roaster", "buyer"]}' \
  http://127.0.0.1:8303/admin/people/maya
```

The provider keeps everything in memory and starts from the seeds each time, so a restart undoes every change. After switching providers, run `./seed.sh` with the app stopped.

## Tests

With the app running, set up as in [01](../01-sign-in/README.md#tests), with the same `PROVIDER`:

```sh
PROVIDER=keycloak pytest tests    # or PROVIDER=idp
```

They put the stock and Maya's roles back.

## Reset

With the app stopped, rebuild the database:

```sh
./seed.sh
```

Forget changes made in Keycloak (every example's realm):

```sh
docker compose -f ../../provider/compose.yaml down
```

The realm comes back on the next `./start.sh` with new ids for its people, so run `./seed.sh` again too: the method rows made at their first sign-in point at the old ids.
