#!/usr/bin/env sh
# Start the provider, then the app at http://safe.localhost:8108. VANTAGE_SERVER names the
# vantage-server binary when it isn't the one on the PATH. PROVIDER picks the provider:
# keycloak (the default), idp or idp-mock; with the last two the app is at
# http://127.0.0.1:8108, and nobody can enter a one-time code (see the README).
set -eu
cd "$(dirname "$0")"
. ../../provider/provider.sh
provider_up
[ -f data/app.db ] || ./seed.sh

export ISSUER="${ISSUER:-$(issuer safe)}"
# The demo secret from provider/realm/safe.json. A deployment sets its own, from its secret store.
# Vantage's provider ignores it: this app is a public client there.
export SECRET_OIDC_CLIENT="${SECRET_OIDC_CLIENT:-demo-only-safe-client-secret-never-reuse}"

exec "${VANTAGE_SERVER:-vantage-server}" --localhost --port 8108 --static web
