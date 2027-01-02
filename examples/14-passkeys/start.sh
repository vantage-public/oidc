#!/usr/bin/env sh
# Start the provider (Vantage's, idp/, at http://localhost:8214, with its night desk on 8414),
# then the kiosk at http://127.0.0.1:8114, until Ctrl-C. PROVIDER must be idp (see the README).
# IDP_SERVER names an Enterprise vantage-server (see ../../provider/provider.sh); PYTHON a Python
# with httpx.
set -eu
cd "$(dirname "$0")"
# The demo secret, in idp/api/idp.yaml and the kiosk alike. A deployment sets its own, from its
# secret store.
export SECRET_OIDC_CLIENT="${SECRET_OIDC_CLIENT:-demo-only-kiosk-client-secret-never-reuse}"
# WebAuthn binds a passkey to a host name: the provider's issuer is `localhost`, not 127.0.0.1.
export IDP_ISSUER="${IDP_ISSUER:-http://localhost:8214}"
. ../../provider/provider.sh
python="${PYTHON:-python3}"
"$python" -c 'import httpx' || { echo "$python needs httpx: pip install httpx" >&2; exit 2; }

provider_start 14 --api desk=127.0.0.1:8414   # the night desk, idp/api/desk.yaml
export DESK_URL="${DESK_URL:-http://127.0.0.1:8414/desk}"

bg_run "$python" kiosk/app.py
wait $!   # until the kiosk stops, or Ctrl-C: provider.sh stops the rest
