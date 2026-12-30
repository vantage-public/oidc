# On behalf of

An employee files an expense, and the expense app asks payroll to pay it back with the next salary. Payroll trusts the expense app to do that for the employee who is signed in, and for nobody else. Its audit log says "for Maya, through the expense app". At night, a reconciliation job reads payroll's totals as itself, with nobody signed in. Neither app has a client secret: each proves who it is with the token its platform gives it, as a Kubernetes pod does.

Payroll is a Vantage API. The expense app and the reconciliation are small Python programs, because a Vantage app can't ask for these tokens yet (CONCERNS.md C23).

## Run it

You need `sqlite3`, `vantage-server` built with Vantage Enterprise, and a Python with `httpx` and `cryptography`. Only Vantage's full provider can do this: see [Provider](#provider).

```sh
PROVIDER=idp VANTAGE_SERVER=/path/to/enterprise/vantage-server PYTHON=/path/to/python ./start.sh
```

It starts four things, and stops them together:

- the workload issuer on 8198 (`workload/issuer.py`), which writes each app's token to `data/tokens/`;
- the provider (`../../provider/start.sh idp`);
- payroll's API at http://127.0.0.1:8111/payroll;
- the expense app at http://127.0.0.1:8110.

## Try it

- Open http://127.0.0.1:8110, sign in as `maya`, and file 4250 cents for a train ticket. The answer is payroll's: the reimbursement's id. Payroll's audit log has it:

  ```sh
  sqlite3 payroll/data/app.db "SELECT action, employee_id, act FROM audit"
  # reimburse|e-118|app:expenses
  ```

- Sign in as `noor`, a contractor who isn't on the payroll: payroll refuses.
- Run the reconciliation: `python3 reconcile.py` prints `1 reimbursements, 42.50 in all`, and the log has `totals||app:reconcile`.

## How it's built

**The platform.** `workload/issuer.py` stands in for a Kubernetes cluster. It publishes a discovery document and its key, and every 10 minutes it writes a token for each service account, valid for an hour:

```json
{ "iss": "http://127.0.0.1:8198", "sub": "system:serviceaccount:finance:expenses",
  "aud": "http://127.0.0.1:8191", "exp": ... }
```

The provider trusts it (`provider/idp/api/vantage_oidc.yaml`):

```yaml
workload_issuers:
  cluster: { issuer: "http://127.0.0.1:8198", audience: "http://127.0.0.1:8191" }
```

and each client names its account (`provider/idp/seeds/seed.sql`):

| client | proof_subject | grants |
|---|---|---|
| `expenses` | `system:serviceaccount:finance:expenses` | caller in `payroll`, with `delegate` |
| `reconcile` | `system:serviceaccount:finance:reconcile` | caller in `payroll`, without |
| `payroll` | — | `resource = http://127.0.0.1:8111/payroll` |

Each time an app goes to `/token`, it sends its current token as `client_assertion` (RFC 7523). The provider checks the signature against the issuer's key, and checks `aud`, `sub` and the lifetime. There is no secret to leak or rotate.

**On behalf of the employee.** `expenses/app.py` signs Maya in with the code flow. Her access token is for the expense app (`aud: expenses`). To call payroll it trades that token (RFC 8693):

```
grant_type=urn:ietf:params:oauth:grant-type:token-exchange
subject_token=<Maya's access token>  subject_token_type=...:access_token
resource=http://127.0.0.1:8111/payroll  client_id=expenses  client_assertion=<its token>
```

The provider gives a token only if the expense app has a caller grant in payroll with `delegate`, and Maya may use payroll. The token is Maya's, for payroll alone, and says who acts for her:

```json
{ "sub": "6d1f…a01", "aud": "http://127.0.0.1:8111/payroll", "client_id": "expenses",
  "act": { "sub": "app:expenses" }, "sid": "…" }
```

It carries Maya's sign-in (`sid`), so it ends when she signs out.

**As itself.** `reconcile.py` asks for `grant_type=client_credentials` with `resource` and its own proof. The token's `sub` is `app:reconcile`, with no `act`, and its role is the caller grant's, `reconciler`.

**Payroll.** `payroll/api/payroll.yaml` takes access tokens made for its address. `payroll/action/caller.yaml` sorts the callers: a token with `act` is an employee, found by `iss` and `sub`, with the acting app beside them. A token without `act` must be an app's own (`sub: app:…`). An employee's own token never gets in. `reimburse` takes only the expense app acting for someone, and `totals` only the reconciliation as itself. Both write the audit row.

## What the framework does

- Checks each app's proof: the workload token's signature, issuer, audience, subject, and an expiry no more than two hours ahead. A wrong one gets `invalid_client` with no reason given. The reason is logged.
- Makes the exchanged token only from a subject token made for the asking app, still live, when the asking app has a `delegate` grant in the target and the person has access there. It adds `act`, keeps the person's role in the target, and never gives a refresh token.
- Gives `client_credentials` only to an app that proved itself and has a caller grant in the target. A public client is refused.
- Writes the address asked for with `resource` (RFC 8707) into `aud`, so a token for payroll opens nothing else.
- At payroll: checks the token's signature, issuer, audience and expiry, and runs `caller` for each new token.

The standards: [RFC 8693](https://www.rfc-editor.org/rfc/rfc8693) (token exchange), [RFC 7523](https://www.rfc-editor.org/rfc/rfc7523) (JWT client assertions), [RFC 8707](https://www.rfc-editor.org/rfc/rfc8707) (resource indicators).

## What stays yours

Which app may act for people where (the `delegate` grants), what each caller may do at payroll, and the audit log.

## Good to know

- `expenses` lists `https://expenses.example.com/callback` beside its local redirect. A client whose redirects are all on this machine counts as public, and a public client can't prove itself (C22).
- Payroll lives at `/payroll`. At the root, the provider would write `http://127.0.0.1:8111/` into `aud`, and payroll wouldn't recognise its own address (C24).
- The exchanged token lasts 10 minutes, and the expense app asks for a new one for each expense.
- The workload issuer makes its key once and keeps it in `data/workload-key.pem`. The provider caches an issuer's keys: when the key was new at each start, the proofs were refused for up to about 45 seconds after the issuer restarted, until the provider fetched the keys again. The issuer signs with ES256, one of the four algorithms the provider takes (RS256, PS256, ES256, EdDSA).
- Payroll refuses Noor with a plain 401 (C19), and the expense app passes it on.

## Before you deploy

- Use your platform's tokens, not `workload/issuer.py`: a Kubernetes projected service account token with the provider as its audience, or GitHub Actions' OIDC token. Point `workload_issuers` at the platform's issuer.
- Serve payroll over https, and set `PAYROLL_URL` and payroll's `resource` to its public address.
- Check the ID token's signature in the expense app. The demo reads it without checking, because it came straight from the token endpoint.

## Provider

Only `PROVIDER=idp`. `start.sh` refuses the others, and the tests skip (C25):

- An `idp-mock`'s clients are all public, so it refuses `client_credentials` ("only for clients that prove themselves") and token exchange. It has no `workload_issuers` either.
- Keycloak's token exchange writes no `act`, and taking a Kubernetes token as a client's proof is a preview feature there. With client secrets instead, the example would lose both of its points.

## Tests

With the apps running, set up as in [01](../01-sign-in/README.md#tests) (with `cryptography` as well), run `PROVIDER=idp pytest tests`. They file reimbursements and leave them in payroll's database.

## Reset

With the apps stopped, `./seed.sh` rebuilds payroll's database. `data/tokens/` is written again at each start.
