#!/usr/bin/env sh
# Start the provider, then the library's MCP server at http://127.0.0.1:8106/mcp, until Ctrl-C.
# PROVIDER picks the provider: keycloak (the default, realm keycloak/realm.json) or idp
# (Vantage's, idp/, on 8206). VANTAGE_SERVER names the vantage-server for the app, IDP_SERVER
# the Enterprise one for idp/, when they aren't `vantage-server` on the PATH (see
# ../../provider/provider.sh).
set -eu
cd "$(dirname "$0")"
. ../../provider/provider.sh
provider_start 06 --api admin=127.0.0.1:8306   # idp: its admin desk, idp/api/admin.yaml
seeded_for="$(cat data/provider 2>/dev/null || :)"
[ -f data/app.db ] && [ "$seeded_for" = "$PROVIDER" ] || ./seed.sh

# The address agents use. Both providers write it into the `aud` of the tokens they make for
# the agent, and the library takes only those.
export MCP_URL="${MCP_URL:-http://127.0.0.1:8106/mcp}"
export MCP_AUDIENCE="${MCP_AUDIENCE:-$MCP_URL}"

app_run --localhost --port 8106
