# Sourced by every example's start.sh, from the example's own folder. PROVIDER picks where people
# sign in:
#
# - keycloak (the default): Keycloak in Docker (compose.yaml, http://localhost:8180). Each example
#   brings its own realm, keycloak/realm.json, imported the first time the example starts;
# - idp: Vantage's identity provider: the example's own project in idp/, served on 127.0.0.1:82NN
#   (NN is the example's number).
#
# Each example's app runs on 81NN. VANTAGE_SERVER names the vantage-server that runs the app (the
# free one is enough); IDP_SERVER names the one that runs idp/, which needs Vantage Enterprise
# (`kind: idp`). IDP_SERVER defaults to VANTAGE_SERVER, so one Enterprise vantage-server can run
# both. The IdP stops with the app; Keycloak keeps running (../../provider/compose.yaml).
#
# This file owns start.sh's EXIT trap: don't set one of your own (it would replace the cleanup).
# Start other background processes with `bg_run`, so they stop with the rest.
PROVIDER="${PROVIDER:-keycloak}"
provider_dir="$(cd ../../provider && pwd)"
VANTAGE_SERVER="${VANTAGE_SERVER:-vantage-server}"
IDP_SERVER="${IDP_SERVER:-$VANTAGE_SERVER}"
KEYCLOAK=http://localhost:8180
example="$(basename "$PWD")"

# provider_start NN [vantage-server arguments]: start the example's provider and export ISSUER,
# its address. The arguments go to idp_start (more APIs of idp/); Keycloak ignores them.
#   keycloak: http://localhost:8180/realms/<the realm in keycloak/realm.json>
#   idp:      http://127.0.0.1:82NN, or IDP_ISSUER
provider_start() {
  number=$1
  shift
  case "$PROVIDER" in
    keycloak)
      if [ ! -f keycloak/realm.json ]; then
        echo "$example runs only with PROVIDER=idp: it has no Keycloak realm (see its README)" >&2
        exit 2
      fi
      keycloak_up
      ISSUER="$(keycloak_issuer "$(realm_name keycloak/realm.json)")" ;;
    idp)
      ISSUER="${IDP_ISSUER:-http://127.0.0.1:82$number}"
      idp_start "82$number" "$@" ;;
    *) echo "PROVIDER=$PROVIDER: use keycloak or idp" >&2; exit 2 ;;
  esac
  export ISSUER
}

# ------------------------------------------------------------------------------------ Keycloak

keycloak_issuer() { echo "$KEYCLOAK/realms/$1"; }

# The top-level "realm" of a realm file.
realm_name() {
  grep -o '"realm" *: *"[^"]*"' "$1" | head -n 1 | sed 's/.*"\([^"]*\)"$/\1/'
}

# Start Keycloak unless it runs, then import each keycloak/*.json whose realm it doesn't have.
# A realm already there is left as it is: `docker compose -f provider/compose.yaml down` forgets
# every realm and every change.
keycloak_up() {
  docker compose -f "$provider_dir/compose.yaml" up --detach --wait
  for file in keycloak/*.json; do
    [ -f "$file" ] || continue
    realm="$(realm_name "$file")"
    status="$(curl --silent --max-time 5 --output /dev/null --write-out '%{http_code}' \
      "$KEYCLOAK/realms/$realm")"
    [ "$status" = 200 ] && continue
    answer="$(curl --silent --fail --show-error --max-time 10 --data grant_type=password \
      --data client_id=admin-cli --data username=admin --data password=demo-admin \
      "$KEYCLOAK/realms/master/protocol/openid-connect/token")" ||
      { echo "Keycloak's admin sign-in failed" >&2; exit 1; }
    token="$(printf '%s' "$answer" | sed 's/.*"access_token":"\([^"]*\)".*/\1/')"
    # A 409 means another realm has a user or client with the same fixed id: give each realm its own.
    curl --silent --fail-with-body --show-error --max-time 30 -H "Authorization: Bearer $token" \
      -H 'Content-Type: application/json' --data-binary "@$file" "$KEYCLOAK/admin/realms"
    echo "imported Keycloak realm $realm from $file"
  done
}

# --------------------------------------------------------------------- Vantage's own provider

mkdir -p "$provider_dir/run"
_started=""
_stop_started() { [ -z "$_started" ] || kill $_started 2>/dev/null || :; }
trap _stop_started EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# bg_run command [arguments]: run a command in the background; it stops when start.sh does.
bg_run() {
  "$@" &
  _started="$_started $!"
}

answers() {
  curl --silent --fail --max-time 1 "$1/.well-known/openid-configuration" >/dev/null
}

# idp_start <port> [vantage-server arguments]: serve idp/api/idp.yaml on 127.0.0.1:<port> with
# IDP_SERVER, in the background, and wait until it answers. ISSUER is the provider's address
# unless IDP_ISSUER says otherwise. More arguments serve more APIs of idp/ in the same process
# (`--api admin=127.0.0.1:83NN`). The demo secrets are set here; a deployment sets its own, from
# its secret store. Its log is provider/run/<example>-idp.log. It stops when start.sh does.
idp_start() {
  port=$1
  shift
  issuer="${IDP_ISSUER:-http://127.0.0.1:$port}"
  if answers "$issuer"; then
    echo "a provider answers at $issuer already: using it" >&2
    return 0
  fi
  log="$provider_dir/run/$example-idp.log"
  ISSUER="$issuer" SECRET_IDP_KEYS=demo-only-idp-keys-secret-never-reuse \
    "$IDP_SERVER" --project idp --api "idp=127.0.0.1:$port" "$@" --localhost >"$log" 2>&1 &
  _started="$_started $!"
  for _ in $(seq 60); do
    answers "$issuer" && return 0
    kill -0 $! 2>/dev/null || break
    sleep 0.5
  done
  echo "the provider at $issuer didn't start (IDP_SERVER must be an Enterprise vantage-server); see $log" >&2
  exit 1
}

# app_run [vantage-server arguments]: run the app with VANTAGE_SERVER until it stops or start.sh
# is stopped (Ctrl-C), then stop what start.sh started.
app_run() {
  "$VANTAGE_SERVER" "$@" &
  _started="$_started $!"
  wait $!
}
