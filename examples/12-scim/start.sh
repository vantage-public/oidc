#!/usr/bin/env sh
# Start the HR system's platform (the workload issuer on 8412), the provider (Vantage's, idp/,
# on 8212, with its admin desk on 8312) and the kitchen rota at http://localhost:8112, until
# Ctrl-C. Then run hr/hr.py to hire and fire. PROVIDER must be idp: Keycloak serves no SCIM (see
# the README). VANTAGE_SERVER names the vantage-server for the rota, IDP_SERVER the Enterprise
# one for idp/ (see ../../provider/provider.sh); PYTHON a Python with httpx and cryptography.
set -eu
cd "$(dirname "$0")"
# The demo secret, in idp/api/idp.yaml and rota/application.yaml alike. A deployment sets its
# own, from its secret store.
export SECRET_OIDC_CLIENT="${SECRET_OIDC_CLIENT:-demo-only-rota-client-secret-never-reuse}"
. ../../provider/provider.sh
python="${PYTHON:-python3}"
"$python" -c 'import httpx, cryptography' || {
  echo "$python needs httpx and cryptography: pip install httpx cryptography" >&2; exit 2; }

# No keycloak/realm.json: provider_start refuses PROVIDER=keycloak, as Keycloak serves no SCIM.
provider_start 12 --api admin=127.0.0.1:8312   # its admin desk, idp/api/admin.yaml
# HR's platform: it writes HR's token to data/tokens/hr. Stopped with the rest.
bg_run "$python" workload/issuer.py
[ -f rota/data/app.db ] || rota/seed.sh

app_run --project rota --localhost --port 8112 --static rota/web
