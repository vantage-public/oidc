#!/usr/bin/env sh
# Start the two branches' providers, then the app at http://localhost:8107, until Ctrl-C.
# PROVIDER picks them: keycloak (the default: two realms, keycloak/emea.json and america.json) or
# idp (Vantage's: the two `kind: idp` APIs of idp/, EMEA on 8207 and America on 8257).
# VANTAGE_SERVER names the vantage-server for the app, IDP_SERVER the Enterprise one for idp/,
# when they aren't `vantage-server` on the PATH (see ../../provider/provider.sh).
set -eu
cd "$(dirname "$0")"
# The demo secrets, in keycloak/*.json and idp/api/*.yaml alike. A deployment sets its own, from
# its secret store.
export SECRET_EMEA_CLIENT="${SECRET_EMEA_CLIENT:-demo-only-emea-client-secret-never-reuse}"
export SECRET_AMERICA_CLIENT="${SECRET_AMERICA_CLIENT:-demo-only-america-client-secret-never-reuse}"
. ../../provider/provider.sh

# Both branches' providers in one vantage-server: idp/api/emea.yaml, idp/api/america.yaml and
# their admin desk, idp/api/admin.yaml on 8307. Its log is provider/run/<example>-idp.log.
two_idps() {
  if answers "$EMEA_ISSUER" && answers "$AMERICA_ISSUER"; then
    echo "providers answer at $EMEA_ISSUER and $AMERICA_ISSUER already: using them" >&2
    return 0
  fi
  log="$provider_dir/run/$example-idp.log"
  SECRET_EMEA_KEYS=demo-only-emea-keys-secret-never-reuse \
  SECRET_AMERICA_KEYS=demo-only-america-keys-secret-never-reuse \
    "$IDP_SERVER" --project idp --api emea=127.0.0.1:8207 --api america=127.0.0.1:8257 \
      --api admin=127.0.0.1:8307 --localhost >"$log" 2>&1 &
  _started="$_started $!"
  for _ in $(seq 60); do
    answers "$EMEA_ISSUER" && answers "$AMERICA_ISSUER" && return 0
    kill -0 $! 2>/dev/null || break
    sleep 0.5
  done
  echo "the providers at $EMEA_ISSUER and $AMERICA_ISSUER didn't start; see $log" >&2
  exit 1
}

case "$PROVIDER" in
  keycloak)
    keycloak_up
    EMEA_ISSUER="${EMEA_ISSUER:-$(keycloak_issuer "$(realm_name keycloak/emea.json)")}"
    AMERICA_ISSUER="${AMERICA_ISSUER:-$(keycloak_issuer "$(realm_name keycloak/america.json)")}" ;;
  idp)
    EMEA_ISSUER="${EMEA_ISSUER:-http://127.0.0.1:8207}"
    AMERICA_ISSUER="${AMERICA_ISSUER:-http://127.0.0.1:8257}"
    export EMEA_ISSUER AMERICA_ISSUER
    two_idps ;;
  *) echo "PROVIDER=$PROVIDER: use keycloak or idp" >&2; exit 2 ;;
esac
export EMEA_ISSUER AMERICA_ISSUER
[ -f data/app.db ] || ./seed.sh

app_run --localhost --port 8107 --static web
