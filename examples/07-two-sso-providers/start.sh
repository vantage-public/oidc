#!/usr/bin/env sh
# Start the two branches' providers, both in one Keycloak, then the app at
# http://equipment.localhost:8107. VANTAGE_SERVER names the vantage-server binary when it isn't
# the one on the PATH.
set -eu
cd "$(dirname "$0")"
docker compose -f ../../provider/compose.yaml up --detach --wait
[ -f data/app.db ] || ./seed.sh

export EMEA_ISSUER="${EMEA_ISSUER:-http://localhost:8180/realms/emea}"
export AMERICA_ISSUER="${AMERICA_ISSUER:-http://localhost:8180/realms/america}"
# The demo secrets from provider/realm/. A deployment sets its own, from its secret store.
export SECRET_EMEA_CLIENT="${SECRET_EMEA_CLIENT:-demo-only-emea-client-secret-never-reuse}"
export SECRET_AMERICA_CLIENT="${SECRET_AMERICA_CLIENT:-demo-only-america-client-secret-never-reuse}"

exec "${VANTAGE_SERVER:-vantage-server}" --localhost --port 8107 --static web
