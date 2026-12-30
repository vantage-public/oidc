#!/usr/bin/env sh
# Start the provider, then the Meter API on port 8115 and the portal at
# http://energy.localhost:8105. When one of the two stops, so does the other. VANTAGE_SERVER
# names the vantage-server binary when it isn't the one on the PATH. PROVIDER picks the
# provider: keycloak (the default), idp or idp-mock; with the last two the portal is at
# http://127.0.0.1:8105 (see ../../provider/provider.sh).
set -eu
cd "$(dirname "$0")"
. ../../provider/provider.sh
provider_up
seeded_for="$(cat meters/data/provider 2>/dev/null || echo keycloak)"
[ -f portal/data/app.db ] && [ -f meters/data/app.db ] && [ "$seeded_for" = "$PROVIDER" ] || ./seed.sh
server="${VANTAGE_SERVER:-vantage-server}"
meters='' portal=''
trap 'kill $meters $portal 2>/dev/null || :; wait' EXIT
trap 'exit 0' INT TERM

export ISSUER="${ISSUER:-$(issuer vantage-oidc)}"
# Whom the Meter API takes tokens for. Keycloak writes `meters` into the portal's access tokens
# (provider/realm/vantage-oidc.json). Vantage's provider writes the client the token is for, the
# portal; it would write the Meter API only for a token asked for with `resource`, which the
# portal doesn't send.
case "$PROVIDER" in
  keycloak) default_audience=meters ;;
  *) default_audience=energy-portal ;;
esac
export METERS_AUDIENCE="${METERS_AUDIENCE:-$default_audience}"
"$server" --project meters --localhost --port 8115 &
meters=$!

export METERS_URL="http://127.0.0.1:8115"
# The demo secret from provider/realm/vantage-oidc.json. A deployment sets its own, from its
# secret store. Vantage's provider ignores it: the portal is a public client there.
export SECRET_OIDC_CLIENT="${SECRET_OIDC_CLIENT:-demo-only-energy-portal-client-secret-never-reuse}"
"$server" --project portal --localhost --port 8105 --static portal/web &
portal=$!

while kill -0 $meters 2>/dev/null && kill -0 $portal 2>/dev/null; do sleep 1; done
echo "one of the two apps stopped, see above" >&2
exit 1
