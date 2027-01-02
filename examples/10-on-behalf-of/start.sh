#!/usr/bin/env sh
# Start the workload issuer on 8498, the provider (idp/, on 8210), payroll's API on 8410 and the
# expense app at http://127.0.0.1:8110, until Ctrl-C; when one stops, so do the others.
# VANTAGE_SERVER names the vantage-server for payroll, IDP_SERVER the Enterprise one for idp/,
# PYTHON a Python with httpx and cryptography. Only PROVIDER=idp: there is no Keycloak realm
# (see the README), and provider_start says so.
set -eu
cd "$(dirname "$0")"
. ../../provider/provider.sh
python="${PYTHON:-python3}"
"$python" -c 'import httpx, cryptography' || {
  echo "$python needs httpx and cryptography: pip install httpx cryptography" >&2; exit 2; }

# The workload issuer first: the provider checks the apps' tokens against its keys. Its tokens
# name the provider in `aud`.
export WORKLOAD_AUDIENCE="${IDP_ISSUER:-http://127.0.0.1:8210}"
rm -f data/tokens/expenses
bg_run "$python" workload/issuer.py
for _ in $(seq 20); do [ -s data/tokens/expenses ] && break; sleep 0.5; done
[ -s data/tokens/expenses ] || {
  echo "the workload issuer wrote no data/tokens/expenses within 10 seconds: is 8498 free?" >&2; exit 1; }

provider_start 10 --api admin=127.0.0.1:8310   # idp: its admin desk, idp/api/admin.yaml
[ -f payroll/data/app.db ] || ./seed.sh

# Payroll's address. The provider writes it into the tokens it makes for payroll (`resource`).
export PAYROLL_URL="${PAYROLL_URL:-http://127.0.0.1:8410/payroll}"
bg_run "$python" expenses/app.py
app_run --project payroll --localhost --port 8410
