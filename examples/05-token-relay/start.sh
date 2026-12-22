#!/usr/bin/env sh
# Start the provider, then the Meter API on port 8115 and the portal at
# http://energy.localhost:8105. When one of the two stops, so does the other. VANTAGE_SERVER
# names the vantage-server binary when it isn't the one on the PATH.
set -eu
cd "$(dirname "$0")"
docker compose -f ../../provider/compose.yaml up --detach --wait
[ -f portal/data/app.db ] && [ -f meters/data/app.db ] || ./seed.sh
server="${VANTAGE_SERVER:-vantage-server}"
meters='' portal=''
trap 'kill $meters $portal 2>/dev/null || :; wait' EXIT
trap 'exit 0' INT TERM

export ISSUER="${ISSUER:-http://localhost:8180/realms/vantage-oidc}"
"$server" --project meters --localhost --port 8115 &
meters=$!

export METERS_URL="http://127.0.0.1:8115"
# The demo secret from provider/realm/vantage-oidc.json. A deployment sets its own, from its
# secret store.
export SECRET_OIDC_CLIENT="${SECRET_OIDC_CLIENT:-demo-only-energy-portal-client-secret-never-reuse}"
"$server" --project portal --localhost --port 8105 --static portal/web &
portal=$!

while kill -0 $meters 2>/dev/null && kill -0 $portal 2>/dev/null; do sleep 1; done
echo "one of the two apps stopped, see above" >&2
exit 1
