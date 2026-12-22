#!/usr/bin/env sh
# Start the provider, then the app at http://127.0.0.1:8104. VANTAGE_SERVER names the
# vantage-server binary when it isn't the one on the PATH. The address isn't `localhost`,
# because browsers share cookies between the ports of one host, and that one is 01's.
set -eu
cd "$(dirname "$0")"
docker compose -f ../../provider/compose.yaml up --detach --wait
[ -f data/app.db ] || ./seed.sh

export ISSUER="${ISSUER:-http://localhost:8180/realms/vantage-oidc}"
# The demo secret from provider/realm/vantage-oidc.json. A deployment sets its own, from its
# secret store.
export SECRET_OIDC_CLIENT="${SECRET_OIDC_CLIENT:-demo-only-front-desk-client-secret-never-reuse}"

exec "${VANTAGE_SERVER:-vantage-server}" --localhost --port 8104 --static web
