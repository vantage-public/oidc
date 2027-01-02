#!/usr/bin/env sh
# Start the provider, then the app at http://127.0.0.1:8104, until Ctrl-C. The address isn't
# `localhost`, because browsers share cookies between the ports of one host, and that one is
# 01's. PROVIDER picks the provider: keycloak (the default, realm keycloak/realm.json) or idp
# (Vantage's, idp/, on 8204). VANTAGE_SERVER names the vantage-server for the app, IDP_SERVER
# the Enterprise one for idp/, when they aren't `vantage-server` on the PATH (see
# ../../provider/provider.sh).
set -eu
cd "$(dirname "$0")"
# The demo secret, in keycloak/realm.json and idp/api/idp.yaml alike. A deployment sets its own,
# from its secret store.
export SECRET_OIDC_CLIENT="${SECRET_OIDC_CLIENT:-demo-only-front-desk-client-secret-never-reuse}"
. ../../provider/provider.sh
provider_start 04 --api admin=127.0.0.1:8304   # idp: its admin desk, idp/api/admin.yaml
[ -f data/app.db ] || ./seed.sh

app_run --localhost --port 8104 --static web
