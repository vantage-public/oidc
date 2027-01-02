#!/usr/bin/env sh
# Start the provider (Vantage's, idp/, on 8215, with its admin desk on 8315), then the on-call
# desk's MCP server at http://127.0.0.1:8115/mcp, until Ctrl-C. PROVIDER must be idp: Keycloak's
# metadata-document clients are an experimental feature that is off here (see the README).
# VANTAGE_SERVER names the vantage-server for the desk, IDP_SERVER the Enterprise one for idp/
# (see ../../provider/provider.sh).
set -eu
cd "$(dirname "$0")"
. ../../provider/provider.sh
# No keycloak/realm.json: provider_start refuses PROVIDER=keycloak.
provider_start 15 --api admin=127.0.0.1:8315   # its admin desk, idp/api/admin.yaml
[ -f data/app.db ] || ./seed.sh

# The address agents use: the provider writes it into the tokens it makes for them, and the desk
# takes only tokens made for it.
export MCP_URL="${MCP_URL:-http://127.0.0.1:8115/mcp}"
app_run --localhost --port 8115
