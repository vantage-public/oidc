#!/usr/bin/env sh
# Start the provider, then the warehouse floor's API at http://127.0.0.1:8109, which the label
# printers call. VANTAGE_SERVER names the vantage-server binary when it isn't the one on the
# PATH. PROVIDER picks the provider: keycloak (the default), idp or idp-mock (see
# ../../provider/provider.sh). With idp, the provider also serves the device desk on 8199.
set -eu
cd "$(dirname "$0")"
. ../../provider/provider.sh
provider_up
seeded_for="$(cat data/provider 2>/dev/null || echo keycloak)"
[ -f data/app.db ] && [ "$seeded_for" = "$PROVIDER" ] || ./seed.sh

export ISSUER="${ISSUER:-$(issuer vantage-oidc)}"
# Whom the floor takes tokens for. Keycloak writes `floor` into the printer's access tokens
# (provider/realm/vantage-oidc.json). Vantage's provider writes the client the token was made
# for: the printer's, `label-printer`.
case "$PROVIDER" in
  keycloak) default_audience=floor ;;
  *) default_audience=label-printer ;;
esac
export FLOOR_AUDIENCE="${FLOOR_AUDIENCE:-$default_audience}"

exec "${VANTAGE_SERVER:-vantage-server}" --localhost --port 8109
