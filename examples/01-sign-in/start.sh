#!/usr/bin/env sh
# Start the provider, then the app at http://localhost:8101. VANTAGE_SERVER names the
# vantage-server binary when it isn't the one on the PATH.
set -eu
cd "$(dirname "$0")"
docker compose -f ../../provider/compose.yaml up --detach --wait
[ -f data/app.db ] || ./seed.sh

export ISSUER="${ISSUER:-http://localhost:8180/realms/vantage-oidc}"
# The demo secret from provider/realm/vantage-oidc.json. A deployment sets its own, from its
# secret store.
export SECRET_OIDC_CLIENT="${SECRET_OIDC_CLIENT:-demo-only-sign-in-client-secret-never-reuse}"

exec "${VANTAGE_SERVER:-vantage-server}" --localhost --port 8101 --static web
