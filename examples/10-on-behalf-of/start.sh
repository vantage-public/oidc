#!/usr/bin/env sh
# Start the provider, the workload issuer on 8198, payroll's API on 8111 and the expense app at
# http://127.0.0.1:8110. When one stops, so do the others. VANTAGE_SERVER names the
# vantage-server binary, PYTHON a Python with httpx and cryptography. PROVIDER must be idp:
# see the README for the others.
set -eu
cd "$(dirname "$0")"
. ../../provider/provider.sh
if [ "$PROVIDER" != idp ]; then
  echo "PROVIDER=$PROVIDER: this example needs Vantage's full provider, PROVIDER=idp (see the README)" >&2
  exit 2
fi
python="${PYTHON:-python3}"
"$python" -c 'import httpx, cryptography' || {
  echo "$python needs httpx and cryptography: pip install httpx cryptography" >&2; exit 2; }

# The workload issuer first: the provider checks the apps' tokens against its keys.
issuer='' payroll='' expenses=''
trap 'kill $issuer $payroll $expenses 2>/dev/null || :; wait' EXIT
trap 'exit 0' INT TERM
"$python" workload/issuer.py &
issuer=$!
for _ in $(seq 20); do [ -s data/tokens/expenses ] && break; sleep 0.5; done

provider_up
[ -f payroll/data/app.db ] || ./seed.sh

export ISSUER="${ISSUER:-$(issuer vantage-oidc)}"
# Payroll's address. The provider writes it into the tokens it makes for payroll (`resource`).
export PAYROLL_URL="${PAYROLL_URL:-http://127.0.0.1:8111/payroll}"
"${VANTAGE_SERVER:-vantage-server}" --project payroll --localhost --port 8111 &
payroll=$!
"$python" expenses/app.py &
expenses=$!

while kill -0 $issuer 2>/dev/null && kill -0 $payroll 2>/dev/null && kill -0 $expenses 2>/dev/null; do
  sleep 1
done
echo "one of the three stopped, see above" >&2
exit 1
