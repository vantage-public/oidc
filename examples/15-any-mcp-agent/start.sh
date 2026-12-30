#!/usr/bin/env sh
# Start the provider, then the on-call desk's MCP server at http://127.0.0.1:8118/mcp.
# VANTAGE_SERVER names the vantage-server binary when it isn't the one on the PATH. PROVIDER is
# idp-mock or idp: Keycloak takes no metadata-document clients here (see the README).
set -eu
cd "$(dirname "$0")"
. ../../provider/provider.sh
if [ "$PROVIDER" = keycloak ]; then
  echo "PROVIDER=keycloak: use idp-mock or idp, see the README (CONCERNS.md C38)" >&2
  exit 2
fi
provider_up
seeded_for="$(cat data/provider 2>/dev/null || echo keycloak)"
[ -f data/app.db ] && [ "$seeded_for" = "$PROVIDER" ] || ./seed.sh

export ISSUER="${ISSUER:-$(issuer vantage-oidc)}"
# The address agents use. The full provider writes it into the tokens it makes for them.
export MCP_URL="${MCP_URL:-http://127.0.0.1:8118/mcp}"
# Whom the desk takes tokens for. The full provider makes them for the address (`resource`).
# An idp-mock refuses `resource` (CONCERNS.md C7) and makes them for the agent: its client id,
# the URL of its metadata document, so the desk takes tokens for that one agent there.
case "$PROVIDER" in
  idp-mock) default_audience=http://127.0.0.1:8119/client.json ;;
  *) default_audience="$MCP_URL" ;;
esac
export MCP_AUDIENCE="${MCP_AUDIENCE:-$default_audience}"

exec "${VANTAGE_SERVER:-vantage-server}" --localhost --port 8118
