#!/usr/bin/env sh
# Start Vantage's identity provider for every realm in realm/, on 127.0.0.1, and wait until each
# answers. `./start.sh idp-mock`: the local mode, ports 8181 to 8185. `./start.sh idp`: the full
# provider on 8191 to 8195, with the idp-mock as the place people sign in. Realm `kiosk` (14) has
# no Keycloak realm, and its full provider's issuer is `localhost`: passkeys need a host name.
# A realm that answers
# already is left as it is. VANTAGE_SERVER names a vantage-server built with Vantage
# Enterprise's `idp` feature. Logs and process ids go to run/; ./stop.sh stops them.
set -eu
cd "$(dirname "$0")"
server="${VANTAGE_SERVER:-vantage-server}"
mkdir -p run

# The API of each realm, by port.
realms="vantage_oidc:1 emea:2 america:3 safe:4 kiosk:5"

answers() {
  curl --silent --fail --max-time 1 "http://127.0.0.1:$1/.well-known/openid-configuration" >/dev/null
}

# serve <project> <api> <port> [VAR=value...]: one realm, in the background. Realm
# vantage_oidc of the full provider also serves its device desk (idp/api/desk.yaml) on 8199, in
# the same process: the desk's `idp::` functions reach only the provider beside them. Realm
# kiosk serves the night manager's desk (idp/api/kiosk_desk.yaml) on 8196 the same way.
serve() {
  project=$1 api=$2 port=$3
  shift 3
  answers "$port" && return 0
  if [ "$project:$api" = idp:vantage_oidc ]; then
    listen="--api $api=127.0.0.1:$port --api desk=127.0.0.1:8199"
  elif [ "$project:$api" = idp:kiosk ]; then
    listen="--api $api=127.0.0.1:$port --api kiosk_desk=127.0.0.1:8196"
  else
    listen="--api $api --port $port"
  fi
  # shellcheck disable=SC2086 # $listen is several arguments
  env "$@" "$server" --project "$project" $listen --localhost \
    >"run/$project-$api.log" 2>"run/$project-$api.err" &
  echo $! >"run/$project-$api.pid"
}

wait_for() {
  for _ in $(seq 60); do answers "$1" && return 0; sleep 0.5; done
  echo "the provider on port $1 didn't start; see provider/run/" >&2
  exit 1
}

mock() {
  for realm in $realms; do serve idp-mock "${realm%:*}" "818${realm#*:}"; done
  for realm in $realms; do wait_for "818${realm#*:}"; done
}

case "${1:-}" in
  idp-mock) mock ;;
  idp)
    mock
    [ -f idp/data/directory.db ] || idp/seed.sh
    for realm in $realms; do
      port="819${realm#*:}" host=127.0.0.1
      [ "${realm%:*}" = kiosk ] && host=localhost
      # The demo secrets. A deployment sets its own, from its secret store.
      serve idp "${realm%:*}" "$port" ISSUER="http://$host:$port" \
        SECRET_IDP_KEYS=demo-only-idp-keys-secret-never-reuse \
        SECRET_UPSTREAM_CLIENT=demo-only-upstream-client-secret-never-reuse
    done
    for realm in $realms; do wait_for "819${realm#*:}"; done
    ;;
  *) echo "usage: $0 idp-mock|idp" >&2; exit 2 ;;
esac
