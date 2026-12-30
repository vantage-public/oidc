#!/usr/bin/env sh
# Start the provider, then the library's MCP server at http://127.0.0.1:8106/mcp. VANTAGE_SERVER
# names the vantage-server binary when it isn't the one on the PATH. PROVIDER picks the
# provider: keycloak (the default), idp or idp-mock (see ../../provider/provider.sh).
set -eu
cd "$(dirname "$0")"
. ../../provider/provider.sh
provider_up
seeded_for="$(cat data/provider 2>/dev/null || echo keycloak)"
[ -f data/app.db ] && [ "$seeded_for" = "$PROVIDER" ] || ./seed.sh

export ISSUER="${ISSUER:-$(issuer vantage-oidc)}"
# The address agents use. The provider writes it into the tokens it makes for them.
export MCP_URL="${MCP_URL:-http://127.0.0.1:8106/mcp}"
# Whom the library takes tokens for: that address. An idp-mock can't make a token for an
# address (it refuses `resource`), only for the agent's client, so there it is the client.
case "$PROVIDER" in
  idp-mock) default_audience=library-agent ;;
  *) default_audience="$MCP_URL" ;;
esac
export MCP_AUDIENCE="${MCP_AUDIENCE:-$default_audience}"

exec "${VANTAGE_SERVER:-vantage-server}" --localhost --port 8106
