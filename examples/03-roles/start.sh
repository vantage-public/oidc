#!/usr/bin/env sh
# Start the provider, then the app at http://roastery.localhost:8103. VANTAGE_SERVER names the
# vantage-server binary when it isn't the one on the PATH. The host name is the app's own, as
# in 02: browsers share cookies between the ports of one host.
set -eu
cd "$(dirname "$0")"
docker compose -f ../../provider/compose.yaml up --detach --wait
[ -f data/app.db ] || ./seed.sh

export ISSUER="${ISSUER:-http://localhost:8180/realms/vantage-oidc}"
# The demo secret from provider/realm/vantage-oidc.json. A deployment sets its own, from its
# secret store.
export SECRET_OIDC_CLIENT="${SECRET_OIDC_CLIENT:-demo-only-roastery-client-secret-never-reuse}"

exec "${VANTAGE_SERVER:-vantage-server}" --localhost --port 8103 --static web
