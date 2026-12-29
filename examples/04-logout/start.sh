#!/usr/bin/env sh
# Start the provider, then the app at http://127.0.0.1:8104. VANTAGE_SERVER names the
# vantage-server binary when it isn't the one on the PATH. The address isn't `localhost`,
# because browsers share cookies between the ports of one host, and that one is 01's. PROVIDER
# picks the provider: keycloak (the default), idp or idp-mock (see ../../provider/provider.sh).
set -eu
cd "$(dirname "$0")"
. ../../provider/provider.sh
provider_up
[ -f data/app.db ] || ./seed.sh

export ISSUER="${ISSUER:-$(issuer vantage-oidc)}"
# The demo secret from provider/realm/vantage-oidc.json. A deployment sets its own, from its
# secret store. Vantage's provider ignores it: this app is a public client there.
export SECRET_OIDC_CLIENT="${SECRET_OIDC_CLIENT:-demo-only-front-desk-client-secret-never-reuse}"

exec "${VANTAGE_SERVER:-vantage-server}" --localhost --port 8104 --static web
