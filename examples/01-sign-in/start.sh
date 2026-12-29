#!/usr/bin/env sh
# Start the provider, then the app at http://localhost:8101. VANTAGE_SERVER names the
# vantage-server binary when it isn't the one on the PATH. PROVIDER picks the provider: keycloak
# (the default), idp or idp-mock (see ../../provider/provider.sh).
set -eu
cd "$(dirname "$0")"
. ../../provider/provider.sh
provider_up
[ -f data/app.db ] || ./seed.sh

export ISSUER="${ISSUER:-$(issuer vantage-oidc)}"
# The demo secret from provider/realm/vantage-oidc.json. A deployment sets its own, from its
# secret store. Vantage's provider has no client secrets: it takes this app as a public client
# (its redirect is on this machine) and ignores the secret.
export SECRET_OIDC_CLIENT="${SECRET_OIDC_CLIENT:-demo-only-sign-in-client-secret-never-reuse}"

exec "${VANTAGE_SERVER:-vantage-server}" --localhost --port 8101 --static web
