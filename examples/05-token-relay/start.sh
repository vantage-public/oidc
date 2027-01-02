#!/usr/bin/env sh
# Start the provider, then the Meter API on port 8155 and the portal at http://127.0.0.1:8105,
# until Ctrl-C. PROVIDER picks the provider: keycloak (the default, realm keycloak/realm.json)
# or idp (Vantage's, idp/, on 8205). VANTAGE_SERVER names the vantage-server for the apps,
# IDP_SERVER the Enterprise one for idp/, when they aren't `vantage-server` on the PATH (see
# ../../provider/provider.sh).
set -eu
cd "$(dirname "$0")"
# The demo secret, in keycloak/realm.json and idp/api/idp.yaml alike. A deployment sets its own,
# from its secret store.
export SECRET_OIDC_CLIENT="${SECRET_OIDC_CLIENT:-demo-only-energy-portal-client-secret-never-reuse}"
. ../../provider/provider.sh
provider_start 05 --api admin=127.0.0.1:8305   # idp: its admin desk, idp/api/admin.yaml
seeded_for="$(cat meters/data/provider 2>/dev/null || :)"
[ -f portal/data/app.db ] && [ -f meters/data/app.db ] && [ "$seeded_for" = "$PROVIDER" ] || ./seed.sh

# The Meter API takes access tokens of ISSUER whose `aud` has `meters`.
bg_run "$VANTAGE_SERVER" --project meters --localhost --port 8155

export METERS_URL="http://127.0.0.1:8155"
app_run --project portal --localhost --port 8105 --static portal/web
