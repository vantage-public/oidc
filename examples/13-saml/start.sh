#!/usr/bin/env sh
# Start the provider, then two old services that speak only SAML: the team wiki at
# http://127.0.0.1:8113 and the staff handbook at http://127.0.0.1:8413, until Ctrl-C. PROVIDER
# picks the provider: keycloak (the default, realm keycloak/realm.json) or idp (Vantage's, idp/,
# on 8213; IDP_SERVER names an Enterprise vantage-server, see ../../provider/provider.sh).
# PYTHON names a Python with httpx and signxml.
set -eu
cd "$(dirname "$0")"
. ../../provider/provider.sh
python="${PYTHON:-python3}"
"$python" -c 'import httpx, signxml' || {
  echo "$python needs httpx and signxml: pip install httpx signxml" >&2; exit 2; }

provider_start 13 --api admin=127.0.0.1:8313   # idp: its admin desk, idp/api/admin.yaml
# Where each service reads the provider's SAML metadata at its start.
case "$PROVIDER" in
  keycloak) metadata="$ISSUER/protocol/saml/descriptor" ;;
  idp) metadata="$ISSUER/saml/metadata" ;;
esac
export IDP_METADATA="${IDP_METADATA:-$metadata}"

bg_run env SP_URL=http://127.0.0.1:8113 SP_NAME="Team wiki" "$python" sp/app.py
bg_run env SP_URL=http://127.0.0.1:8413 SP_NAME="Staff handbook" "$python" sp/app.py
wait $!   # until the handbook stops, or Ctrl-C: provider.sh stops the rest
