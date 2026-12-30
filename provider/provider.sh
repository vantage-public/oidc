# Sourced by every example's start.sh, from the example's own folder. PROVIDER picks where people
# sign in:
#
# - keycloak (the default): Keycloak in Docker, compose.yaml, with the realms in realm/;
# - idp-mock: Vantage's identity provider in its local mode, idp-mock/: pick a person, no password;
# - idp: Vantage's identity provider, idp/: people, clients and grants in tables, signing in
#   through the idp-mock as their upstream.
#
# The two Vantage ones need a vantage-server built with Vantage Enterprise's `idp` feature
# (VANTAGE_SERVER names it). They keep running after the app stops, as Keycloak does: stop them
# with ../../provider/stop.sh.
PROVIDER="${PROVIDER:-keycloak}"
provider_dir="$(cd ../../provider && pwd)"

# The issuer of a realm: issuer vantage-oidc, issuer emea, issuer america, issuer safe.
issuer() {
  case "$PROVIDER" in
    keycloak) echo "http://localhost:8180/realms/$1" ;;
    idp-mock) echo "http://127.0.0.1:$(provider_port mock "$1")" ;;
    idp) if [ "$1" = kiosk ]; then host=localhost; else host=127.0.0.1; fi   # 14: passkeys
         echo "http://$host:$(provider_port idp "$1")" ;;
  esac
}

# One port per realm: an IdP is the issuer at the root of its address.
provider_port() {
  case "$1:$2" in
    mock:vantage-oidc) echo 8181 ;; mock:emea) echo 8182 ;; mock:america) echo 8183 ;; mock:safe) echo 8184 ;;
    idp:vantage-oidc) echo 8191 ;; idp:emea) echo 8192 ;; idp:america) echo 8193 ;; idp:safe) echo 8194 ;;
    mock:kiosk) echo 8185 ;; idp:kiosk) echo 8195 ;;
  esac
}

# Starts the provider, unless it answers already.
provider_up() {
  case "$PROVIDER" in
    keycloak) docker compose -f "$provider_dir/compose.yaml" up --detach --wait ;;
    idp-mock) "$provider_dir/start.sh" idp-mock ;;
    idp) "$provider_dir/start.sh" idp ;;
    *) echo "PROVIDER=$PROVIDER: use keycloak, idp or idp-mock" >&2; exit 2 ;;
  esac
}
