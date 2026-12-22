#!/usr/bin/env sh
# Start the provider, then the library's MCP server at http://127.0.0.1:8106/mcp. VANTAGE_SERVER
# names the vantage-server binary when it isn't the one on the PATH.
set -eu
cd "$(dirname "$0")"
docker compose -f ../../provider/compose.yaml up --detach --wait
[ -f data/app.db ] || ./seed.sh

export ISSUER="${ISSUER:-http://localhost:8180/realms/vantage-oidc}"
# The address agents use. The provider writes it into the tokens it makes for them.
export MCP_URL="${MCP_URL:-http://127.0.0.1:8106/mcp}"

exec "${VANTAGE_SERVER:-vantage-server}" --localhost --port 8106
