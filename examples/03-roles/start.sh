#!/usr/bin/env sh
# Start the provider, then the app at http://127.0.0.1:8103, until Ctrl-C. PROVIDER picks the
# provider: keycloak (the default, realm keycloak/realm.json) or idp (Vantage's, idp/, on 8203).
# VANTAGE_SERVER names the vantage-server for the app, IDP_SERVER the Enterprise one for idp/,
# when they aren't `vantage-server` on the PATH (see ../../provider/provider.sh).
set -eu
cd "$(dirname "$0")"
# The demo secret, in keycloak/realm.json and idp/api/idp.yaml alike. A deployment sets its own,
# from its secret store.
export SECRET_OIDC_CLIENT="${SECRET_OIDC_CLIENT:-demo-only-roastery-client-secret-never-reuse}"
. ../../provider/provider.sh
provider_start 03 --api admin=127.0.0.1:8303   # idp: its admin desk, idp/api/admin.yaml
[ -f data/app.db ] || ./seed.sh

app_run --localhost --port 8103 --static web
