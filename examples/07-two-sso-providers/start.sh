#!/usr/bin/env sh
# Start the two branches' providers, both in one Keycloak, then the app at
# http://equipment.localhost:8107. VANTAGE_SERVER names the vantage-server binary when it isn't
# the one on the PATH. PROVIDER picks the provider: keycloak (the default), idp or idp-mock,
# where the branches are two providers of their own and the app is at http://127.0.0.1:8107
# (see ../../provider/provider.sh).
set -eu
cd "$(dirname "$0")"
. ../../provider/provider.sh
provider_up
[ -f data/app.db ] || ./seed.sh

export EMEA_ISSUER="${EMEA_ISSUER:-$(issuer emea)}"
export AMERICA_ISSUER="${AMERICA_ISSUER:-$(issuer america)}"
# The demo secrets from provider/realm/. A deployment sets its own, from its secret store.
# Vantage's provider ignores them: the app is a public client there.
export SECRET_EMEA_CLIENT="${SECRET_EMEA_CLIENT:-demo-only-emea-client-secret-never-reuse}"
export SECRET_AMERICA_CLIENT="${SECRET_AMERICA_CLIENT:-demo-only-america-client-secret-never-reuse}"

exec "${VANTAGE_SERVER:-vantage-server}" --localhost --port 8107 --static web
