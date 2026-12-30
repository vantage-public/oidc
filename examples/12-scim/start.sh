#!/usr/bin/env sh
# Start the HR system's platform (the workload issuer on 8114), the provider, and the kitchen
# rota at http://127.0.0.1:8113. When one stops, so do the others. Then run hr/hr.py to hire
# and fire. VANTAGE_SERVER names the vantage-server binary, PYTHON a Python with httpx and
# cryptography. PROVIDER must be idp: see the README for the others.
set -eu
cd "$(dirname "$0")"
. ../../provider/provider.sh
if [ "$PROVIDER" != idp ]; then
  echo "PROVIDER=$PROVIDER: SCIM needs Vantage's full provider, PROVIDER=idp (see the README)" >&2
  exit 2
fi
python="${PYTHON:-python3}"
"$python" -c 'import httpx, cryptography' || {
  echo "$python needs httpx and cryptography: pip install httpx cryptography" >&2; exit 2; }

issuer='' rota=''
trap 'kill $issuer $rota 2>/dev/null || :; wait' EXIT
trap 'exit 0' INT TERM
"$python" workload/issuer.py &
issuer=$!

provider_up
[ -f rota/data/app.db ] || rota/seed.sh

export ISSUER="${ISSUER:-$(issuer vantage-oidc)}"
# Vantage's provider takes the rota as a public client and ignores this; the app needs one.
export SECRET_OIDC_CLIENT="${SECRET_OIDC_CLIENT:-demo-only-rota-client-secret-never-reuse}"
"${VANTAGE_SERVER:-vantage-server}" --project rota --localhost --port 8113 --static rota/web &
rota=$!

while kill -0 $issuer 2>/dev/null && kill -0 $rota 2>/dev/null; do
  sleep 1
done
echo "one of the two stopped, see above" >&2
exit 1
