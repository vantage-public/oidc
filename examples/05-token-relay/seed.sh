#!/usr/bin/env sh
# Build each app's data/app.db from its seeds/, replacing what was there. Stop the apps first.
# The customers' accounts are at the provider PROVIDER names (keycloak, the default, or idp):
# seed again after changing it. start.sh does when it finds the seed was for another.
set -eu
cd "$(dirname "$0")"
PROVIDER="${PROVIDER:-keycloak}"
for app in portal meters; do
  mkdir -p "$app/data"
  rm -f "$app/data/app.db" "$app/data/app.db-wal" "$app/data/app.db-shm"
done
sqlite3 -bail portal/data/app.db ".read portal/seeds/schema.sql"
sqlite3 -bail meters/data/app.db ".read meters/seeds/schema.sql" ".read meters/seeds/seed.sql"
# Each customer's account: the issuer, and their `sub` there. Keycloak's are the users' ids in
# keycloak/realm.json; the Vantage provider's are the people's ids in idp/seeds/person.yaml.
case "$PROVIDER" in
  keycloak) iss=http://localhost:8180/realms/05-token-relay
            maya=6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d0501 omar=6d1f0a52-3c1e-4a53-9a0e-2f6b7c0d0502 ;;
  idp) iss="${IDP_ISSUER:-http://127.0.0.1:8205}" maya=maya omar=omar ;;
  *) echo "PROVIDER=$PROVIDER: use keycloak or idp" >&2; exit 2 ;;
esac
sqlite3 -bail meters/data/app.db "INSERT INTO auth_method (person, kind, subject, created_at) VALUES
  ('c-1041', '$iss', '$iss|$maya', unixepoch()),
  ('c-1077', '$iss', '$iss|$omar', unixepoch());"
echo "$PROVIDER" >meters/data/provider
echo "seeded portal/data/app.db and meters/data/app.db, for $PROVIDER"
