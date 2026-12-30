#!/usr/bin/env sh
# Start the provider and the payouts app at http://127.0.0.1:8112. PYTHON names a Python with
# httpx. STEP_UP says what a payout over 10,000 asks of the provider: `mfa` at Keycloak, where
# a second factor shows in `acr`; `fresh` (a new sign-in only) at Vantage's provider, whose
# upstream here can't vouch for one (see the README).
set -eu
cd "$(dirname "$0")"
. ../../provider/provider.sh
python="${PYTHON:-python3}"
"$python" -c 'import httpx' || { echo "$python needs httpx: pip install httpx" >&2; exit 2; }

provider_up
export ISSUER="${ISSUER:-$(issuer vantage-oidc)}"
if [ "$PROVIDER" = keycloak ]; then
  export STEP_UP="${STEP_UP:-mfa}"
  export CLIENT_SECRET="${CLIENT_SECRET:-demo-only-payouts-client-secret-never-reuse}"
else
  export STEP_UP="${STEP_UP:-fresh}"
fi
exec "$python" payouts/app.py
