#!/usr/bin/env sh
# Start the provider, then two old services that speak only SAML: the team wiki at
# http://127.0.0.1:8115 and the staff handbook at http://127.0.0.1:8116. When one stops, so does
# the other. PYTHON names a Python with httpx and signxml. PROVIDER: keycloak (the default) or
# idp; an idp-mock has no SAML (see the README).
set -eu
cd "$(dirname "$0")"
. ../../provider/provider.sh
if [ "$PROVIDER" = idp-mock ]; then
  echo "PROVIDER=idp-mock: an idp-mock has no SAML; use idp or keycloak (see the README)" >&2
  exit 2
fi
python="${PYTHON:-python3}"
"$python" -c 'import httpx, signxml' || {
  echo "$python needs httpx and signxml: pip install httpx signxml" >&2; exit 2; }

provider_up
case "$PROVIDER" in
  keycloak) metadata="$(issuer vantage-oidc)/protocol/saml/descriptor" ;;
  idp) metadata="$(issuer vantage-oidc)/saml/metadata" ;;
esac
export IDP_METADATA="${IDP_METADATA:-$metadata}"

wiki='' handbook=''
trap 'kill $wiki $handbook 2>/dev/null || :; wait' EXIT
trap 'exit 0' INT TERM
SP_URL=http://127.0.0.1:8115 SP_NAME="Team wiki" "$python" sp/app.py &
wiki=$!
SP_URL=http://127.0.0.1:8116 SP_NAME="Staff handbook" "$python" sp/app.py &
handbook=$!

while kill -0 $wiki 2>/dev/null && kill -0 $handbook 2>/dev/null; do
  sleep 1
done
echo "one of the two stopped, see above" >&2
exit 1
