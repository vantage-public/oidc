#!/usr/bin/env sh
# Start the provider, then the warehouse floor's API at http://127.0.0.1:8109, which the label
# printers call, until Ctrl-C. PROVIDER picks the provider: keycloak (the default, realm
# keycloak/realm.json) or idp (Vantage's, idp/, on 8209, with the device desk on 8309).
# VANTAGE_SERVER names the vantage-server for the floor, IDP_SERVER the Enterprise one for idp/,
# when they aren't `vantage-server` on the PATH (see ../../provider/provider.sh).
set -eu
cd "$(dirname "$0")"
. ../../provider/provider.sh
provider_start 09 --api desk=127.0.0.1:8309   # idp: the device desk, idp/api/desk.yaml
seeded_for="$(cat data/provider 2>/dev/null || echo none)"
[ -f data/app.db ] && [ "$seeded_for" = "$PROVIDER" ] || ./seed.sh

app_run --localhost --port 8109
